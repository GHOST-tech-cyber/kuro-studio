# KURO Phase 7A — Shopping command routing and approved search hand-off

## Problem addressed

The Android preview previously handled every command starting with `open` as an installed-app launch. A multi-step request such as `open Amazon and find the wireless Hall Effect keyboard under 8K` was therefore treated as an app name instead of a shopping request.

## Change

- Recognise a bounded set of product-search requests that mention Amazon and a product category.
- Extract the product phrase and a simple budget expression such as `under 8K`.
- Prepare an HTTPS Amazon search URL.
- Show the marketplace, search phrase and limits before any hand-off.
- Require a separate tap on **Open Amazon search** before Android receives the URL.
- Keep plain commands such as `open Amazon` and `open YouTube` on the existing exact-app-launch path.

## Important limits

This is a command-routing and hand-off improvement, not live product research. The preview does not read Amazon pages, verify current stock or prices, inspect specifications, rank products or compare listings. It opens the prepared search in the user's selected browser or app only after approval. Adding a live, free-first research provider and connecting the shared Python workflow engine remain separate integration work.

No cart action, login, form submission, purchase or payment is performed. The search proposal is temporary in app memory and is not persisted by KURO.
