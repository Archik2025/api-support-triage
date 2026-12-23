# Limits

Basic allows 20 calls a minute and Plus allows 100. Above that, calls fail with `SLOW_DOWN`. Wait for the next minute.

## Monthly calls

When the calls in your tier are used up, calls fail with `NO_CALLS_LEFT` until the first of the month.
