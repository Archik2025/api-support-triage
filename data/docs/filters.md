# Filters

Filters narrow the results of `GET /companies`. Several filters together mean "and".

## Available filters

`country`, `industry`, `employees_min`, `employees_max`, `founded_after` and `updated_since`.

## Date format

Dates use `YYYY-MM-DD`, such as `2020-02-01`. Any other format returns 400 with the code `invalid_parameter`.

## Country and industry codes

Use two-letter country codes in capitals, such as `GB`. Get industry codes from `GET /industries`. Full names are not accepted.

## Unknown parameters

A parameter name we do not recognise returns 400. It is never ignored.
