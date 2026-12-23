# Getting started

Larkfield Data API serves company records over HTTPS. Responses are JSON.

## Base URL

All requests go to `https://api.larkfield.example/v1`. Plain HTTP is not supported.

## Your first request

Send your API key in the `X-Api-Key` header and call `GET /companies?country=GB`. A working request returns status 200 and a `data` list.

## Request IDs

Every response has an `X-Request-Id` header, such as `req_100001`. Include it when you contact support so we can find the exact call.
