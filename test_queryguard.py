"""Comprehensive tests for QueryGuard SQL analyzer."""
import pytest, json
from queryguard import analyze_sql, scan_path, format_report, ScanResult, Finding, main


class TestAnalyzeSQL:
    def test_select_star_detected(self):
        assert any(f.rule == "no-select-star" for f in analyze_sql("SELECT * FROM users"))

    def test_clean_query_no_findings(self):
        assert analyze_sql("SELECT id, name FROM users WHERE active=1 LIMIT 10") == []

    def test_delete_without_where_critical(self):
        findings = analyze_sql("DELETE FROM orders")
        assert any(f.rule == "missing-where" and f.severity == "critical" for f in findings)

    def test_delete_with_where_passes(self):
        assert not any(f.rule == "missing-where" for f in analyze_sql("DELETE FROM orders WHERE id=5"))

    def test_update_without_where(self):
        assert any(f.rule == "missing-where" for f in analyze_sql("UPDATE users SET active=0"))

    def test_update_with_where_passes(self):
        assert not any(f.rule == "missing-where" for f in analyze_sql("UPDATE users SET x=1 WHERE id=1"))

    def test_cross_join_critical(self):
        findings = analyze_sql("SELECT a.id FROM users a CROSS JOIN orders b")
        assert any(f.rule == "cartesian-join" and f.severity == "critical" for f in findings)

    def test_order_without_limit(self):
        assert any(f.rule == "order-no-limit" for f in analyze_sql("SELECT id FROM t ORDER BY ts"))

    def test_order_with_limit_passes(self):
        assert not any(f.rule == "order-no-limit" for f in analyze_sql("SELECT id FROM t ORDER BY ts LIMIT 10"))

    def test_leading_wildcard(self):
        assert any(f.rule == "leading-wildcard" for f in analyze_sql("SELECT id FROM t WHERE name LIKE '%foo'"))

    def test_union_without_all(self):
        assert any(f.rule == "union-no-all" for f in analyze_sql("SELECT id FROM a UNION SELECT id FROM b"))

    def test_union_all_passes(self):
        assert not any(f.rule == "union-no-all" for f in analyze_sql("SELECT id FROM a UNION ALL SELECT id FROM b"))

    def test_deep_nesting_detected(self):
        sql = "SELECT * FROM (SELECT * FROM (SELECT * FROM (SELECT 1)))"
        assert any(f.rule == "deep-nesting" for f in analyze_sql(sql))

    def test_subquery_in_in(self):
        assert any(f.rule == "subquery-in-in" for f in analyze_sql("SELECT id FROM t WHERE x IN (SELECT id FROM t2)"))

    def test_cost_estimation_values(self):
        findings = analyze_sql("DELETE FROM users")
        where_findings = [f for f in findings if f.rule == "missing-where"]
        assert where_findings[0].cost_usd == 50.0

    def test_multiple_issues_stacked(self):
        sql = "SELECT * FROM a CROSS JOIN b ORDER BY ts"
        findings = analyze_sql(sql)
        rules = {f.rule for f in findings}
        assert "no-select-star" in rules
        assert "cartesian-join" in rules
        assert "order-no-limit" in rules


class TestScanPath:
    def test_sql_file_with_issues(self, tmp_path):
        (tmp_path / "bad.sql").write_text("SELECT * FROM t ORDER BY ts;")
        results = scan_path(str(tmp_path / "bad.sql"))
        assert len(results) == 1 and not results[0].passed

    def test_clean_sql_file_passes(self, tmp_path):
        (tmp_path / "ok.sql").write_text("SELECT id FROM t WHERE id=1 LIMIT 1;")
        assert scan_path(str(tmp_path / "ok.sql"))[0].passed

    def test_python_file_extraction(self, tmp_path):
        (tmp_path / "app.py").write_text('q = """SELECT * FROM orders"""\n')
        results = scan_path(str(tmp_path / "app.py"))
        assert any(f.rule == "no-select-star" for f in results[0].findings)

    def test_directory_recursive_scan(self, tmp_path):
        sub = tmp_path / "sub"
        sub.mkdir()
        (tmp_path / "a.sql").write_text("SELECT * FROM t;")
        (sub / "b.sql").write_text("SELECT id FROM t LIMIT 1;")
        assert len(scan_path(str(tmp_path))) == 2

    def test_total_cost_aggregation(self, tmp_path):
        (tmp_path / "q.sql").write_text("SELECT * FROM a CROSS JOIN b;")
        result = scan_path(str(tmp_path / "q.sql"))[0]
        assert result.total_cost >= 105.0  # select_star(5) + cross_join(100) + order maybe


class TestFormatReport:
    def test_json_output_structure(self):
        r = ScanResult("test.sql", [Finding("x", "high", "msg", 5.0)])
        data = json.loads(format_report([r], 'json'))
        assert data[0]['file'] == 'test.sql'
        assert data[0]['findings'][0]['rule'] == 'x'
        assert data[0]['passed'] is False

    def test_text_blocked_output(self):
        r = ScanResult("t.sql", [Finding("x", "critical", "bad", 50.0)])
        assert "BLOCKED" in format_report([r])

    def test_text_passed_output(self):
        assert "PASSED" in format_report([ScanResult("t.sql")])


class TestCLI:
    def test_exit_code_1_on_critical(self, tmp_path):
        (tmp_path / "q.sql").write_text("DELETE FROM users;")
        with pytest.raises(SystemExit) as exc:
            main([str(tmp_path)])
        assert exc.value.code == 1

    def test_exit_code_0_on_clean(self, tmp_path):
        (tmp_path / "q.sql").write_text("SELECT id FROM t WHERE id=1 LIMIT 1;")
        with pytest.raises(SystemExit) as exc:
            main([str(tmp_path)])
        assert exc.value.code == 0

    def test_max_cost_gate_blocks(self, tmp_path):
        (tmp_path / "q.sql").write_text("SELECT id FROM a UNION SELECT id FROM b;")
        with pytest.raises(SystemExit) as exc:
            main([str(tmp_path), '--max-cost', '0.01'])
        assert exc.value.code == 1

    def test_json_format_flag(self, tmp_path, capsys):
        (tmp_path / "q.sql").write_text("SELECT id FROM t WHERE id=1 LIMIT 1;")
        with pytest.raises(SystemExit):
            main([str(tmp_path), '--format', 'json'])
        out = capsys.readouterr().out
        data = json.loads(out)
        assert isinstance(data, list)
