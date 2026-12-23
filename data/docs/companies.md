# Companies

A company record holds the name, country, industry, employee count and founding date.

## Listing companies

`GET /companies` returns records that match your filters, one page at a time.

## Getting one company

`GET /companies/{company_id}` returns one record. IDs look like `co_58213`.

## Searching by name

`GET /companies/search?q=` matches words in company names. It needs at least 2 characters.

## Locations

`GET /companies/{company_id}/locations` returns registered and trading addresses.

## Record fields

`employee_count` is an integer. `founded_on` is a date. Every field is always sent, and a value we do not know is `null`. Field names and types do not change within v1.

## Merged records

When two records are merged, the old ID keeps working for 12 months. It returns the record that was kept.
