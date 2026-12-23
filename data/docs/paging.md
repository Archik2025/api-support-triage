# Paging

List endpoints return results in pages.

## Page size

`per_page` sets the number of results in a page. The default and the maximum are both 100.

## Reading all pages

Start with `page=1`. Each response includes `total` and `has_more`. While `has_more` is true, add 1 to `page` and call again with the same filters.

## Stable order while paging

Add `sort=id` when you read many pages. Records that change during the read then stay in the same place.
