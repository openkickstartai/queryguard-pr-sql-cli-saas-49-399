# QueryGuard 🛡️

**PR-level SQL cost estimation & anti-pattern interceptor.**

Stop expensive, dangerous SQL queries from reaching production. QueryGuard analyzes SQL in your codebase, estimates cost impact on BigQuery/Snowflake/Redshift, and blocks PRs containing performance anti-patterns.

## 🚀 Quick Start

```bash
pip install queryguard

# Scan current directory
queryguard .

# Scan specific file
queryguard queries/report.sql

# JSON output for CI
queryguard . --format json

# Set cost threshold gate
queryguard . --max-cost 50.00
```

## ⚡ What It Detects

| Rule | Severity | Est. Cost Impact |
|------|----------|------------------|
| `no-select-star` | 🟠 HIGH | $5/query |
| `missing-where` | 🔴 CRITICAL | $50/query |
| `cartesian-join` | 🔴 CRITICAL | $100/query |
| `order-no-limit` | 🟠 HIGH | $10/query |
| `leading-wildcard` | 🟠 HIGH | $15/query |
| `union-no-all` | 🟡 MEDIUM | $2/query |
| `subquery-in-in` | 🟡 MEDIUM | $8/query |
| `deep-nesting` | 🟡 MEDIUM | $8/query |

## 🔧 CI/CD Integration (GitHub Actions)

```yaml
- uses: actions/setup-python@v5
  with:
    python-version: '3.11'
- run: pip install queryguard
- run: queryguard . --max-cost 100.00
```

## 💰 Pricing

| Feature | Free | Pro ($49/mo) | Enterprise ($399/mo) |
|---------|------|-------------|---------------------|
| 8 built-in rules | ✅ | ✅ | ✅ |
| CLI scanning (.sql, .py) | ✅ | ✅ | ✅ |
| JSON/Text reports | ✅ | ✅ | ✅ |
| `--max-cost` gate | ✅ | ✅ | ✅ |
| BigQuery/Snowflake dry-run cost | ❌ | ✅ | ✅ |
| Custom rules (YAML config) | ❌ | ✅ | ✅ |
| GitHub PR review comments | ❌ | ✅ | ✅ |
| dbt model analysis | ❌ | ✅ | ✅ |
| SARIF output for code scanning | ❌ | ✅ | ✅ |
| Slack/Teams alerts | ❌ | ❌ | ✅ |
| Historical cost tracking dashboard | ❌ | ❌ | ✅ |
| SSO / SAML | ❌ | ❌ | ✅ |
| Priority support + SLA | ❌ | ❌ | ✅ |
| Seats | 1 | 10 | Unlimited |

## 📊 Why Pay for QueryGuard?

**The math is simple:**

- Average team spends **$10K–100K/month** on cloud data warehouse
- **30%** of queries have avoidable cost inefficiencies
- One `SELECT *` on a 10TB BigQuery table costs **$50 per execution**
- One missing partition filter can cost **$500/day** in recurring jobs

**QueryGuard Pro pays for itself with the first blocked query.**

> "We caught a CROSS JOIN in a dbt model during PR review that would have scanned 2TB daily. QueryGuard saved us $3,000/month." — Data Engineering Lead

## 🛠 Development

```bash
git clone https://github.com/queryguard/queryguard
cd queryguard
pip install -r requirements.txt
pytest test_queryguard.py -v
```

## License

MIT (Free tier) | Commercial license required for Pro/Enterprise features.
