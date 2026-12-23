# Financials and officers

These endpoints need the Growth or Scale plan.

## Financials endpoint

`GET /companies/{company_id}/financials` returns yearly revenue, profit and total assets where a company has published them.

## Missing financial years

Many small companies do not publish accounts. A year with no published accounts is left out of the response.

## Officers endpoint

`GET /companies/{company_id}/officers` returns the roles listed in the public company register.
