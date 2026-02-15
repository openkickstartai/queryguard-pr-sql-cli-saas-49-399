"""QueryGuard - SQL cost & anti-pattern guard for CI/CD pipelines."""
import re, os, sys, json, glob, argparse
from dataclasses import dataclass, field, asdict
from typing import List

RULES = [
    (r'\bSELECT\s+\*', "high", "no-select-star",
     "SELECT * scans all columns; specify only needed columns to reduce cost", 5.0),
    (r'\bCROSS\s+JOIN\b', "critical", "cartesian-join",
     "CROSS JOIN creates cartesian product; data volume and cost explode", 100.0),
    (r"LIKE\s+'%", "high", "leading-wildcard",
     "Leading wildcard prevents index usage causing full table scan", 15.0),
    (r'\bUNION\b(?!\s+ALL)', "medium", "union-no-all",
     "UNION deduplicates rows which is costly; use UNION ALL if possible", 2.0),
    (r'IN\s*\(\s*SELECT\b', "medium", "subquery-in-in",
     "Subquery inside IN clause; consider rewriting as JOIN", 8.0),
]


@dataclass
class Finding:
    rule: str
    severity: str
    message: str
    cost_usd: float = 0.0


@dataclass
class ScanResult:
    file: str
    findings: List[Finding] = field(default_factory=list)

    @property
    def total_cost(self):
        return sum(f.cost_usd for f in self.findings)

    @property
    def passed(self):
        return not any(f.severity in ("critical", "high") for f in self.findings)


def analyze_sql(sql: str) -> List[Finding]:
    upper = sql.upper()
    findings = []
    for pattern, sev, rule, msg, cost in RULES:
        if re.search(pattern, upper, re.DOTALL):
            findings.append(Finding(rule, sev, msg, cost))
    if re.search(r'\b(DELETE\s+FROM|UPDATE\b[^;]*?\bSET)\b', upper) and 'WHERE' not in upper:
        findings.append(Finding("missing-where", "critical",
                                "DELETE/UPDATE without WHERE clause affects all rows", 50.0))
    if 'ORDER BY' in upper and 'LIMIT' not in upper:
        findings.append(Finding("order-no-limit", "high",
                                "ORDER BY without LIMIT sorts entire dataset", 10.0))
    depth = max_d = 0
    for c in sql:
        if c == '(':
            depth += 1
            max_d = max(max_d, depth)
        elif c == ')':
            depth -= 1
    if max_d >= 3:
        findings.append(Finding("deep-nesting", "medium",
                                f"Query nesting depth {max_d}; consider using CTEs", 8.0))
    return findings


def extract_sql(filepath: str) -> List[str]:
    content = open(filepath, encoding='utf-8', errors='ignore').read()
    if filepath.endswith('.sql'):
        return [s.strip() for s in content.split(';') if s.strip()]
    sqls = []
    for m in re.finditer(r'(?:\"\"\"|\'\'\')\s*(.*?)\s*(?:\"\"\"|\'\'\')' , content, re.DOTALL):
        if re.search(r'\b(SELECT|INSERT|UPDATE|DELETE)\b', m.group(1), re.I):
            sqls.append(m.group(1))
    return sqls


def scan_path(path: str, exts=('.sql', '.py')) -> List[ScanResult]:
    files = [path] if os.path.isfile(path) else [
        f for ext in exts
        for f in glob.glob(os.path.join(path, '**', f'*{ext}'), recursive=True)]
    results = []
    for fp in files:
        findings = []
        for sql in extract_sql(fp):
            findings.extend(analyze_sql(sql))
        results.append(ScanResult(file=fp, findings=findings))
    return results


def format_report(results: List[ScanResult], fmt='text') -> str:
    if fmt == 'json':
        return json.dumps([{'file': r.file, 'passed': r.passed, 'cost': r.total_cost,
            'findings': [asdict(f) for f in r.findings]} for r in results], indent=2)
    icons = {"critical": "\U0001f534", "high": "\U0001f7e0", "medium": "\U0001f7e1", "low": "\U0001f535"}
    lines = ["QueryGuard SQL Analysis Report", "=" * 50]
    for r in results:
        if not r.findings:
            continue
        lines.append(f"\n{r.file} (${r.total_cost:.2f} est. cost impact)")
        for f in r.findings:
            lines.append(f"  {icons.get(f.severity, 'o')} [{f.severity.upper()}] {f.rule}: {f.message} (${f.cost_usd:.2f})")
    total = sum(r.total_cost for r in results)
    blocked = any(not r.passed for r in results)
    lines += ["", f"Findings: {sum(len(r.findings) for r in results)} | Est. cost impact: ${total:.2f}",
              "BLOCKED - fix critical/high issues before merging" if blocked else "PASSED", "=" * 50]
    return "\n".join(lines)


def main(argv=None):
    p = argparse.ArgumentParser(prog='queryguard', description='SQL cost & anti-pattern guard')
    p.add_argument('path', nargs='?', default='.', help='File or directory to scan')
    p.add_argument('--format', choices=['text', 'json'], default='text')
    p.add_argument('--max-cost', type=float, default=None, help='Fail if est. cost exceeds threshold')
    p.add_argument('--exts', default='.sql,.py', help='File extensions to scan')
    args = p.parse_args(argv)
    results = scan_path(args.path, tuple(args.exts.split(',')))
    print(format_report(results, args.format))
    blocked = any(not r.passed for r in results)
    if args.max_cost is not None and sum(r.total_cost for r in results) > args.max_cost:
        blocked = True
    sys.exit(1 if blocked else 0)


if __name__ == '__main__':
    main()
