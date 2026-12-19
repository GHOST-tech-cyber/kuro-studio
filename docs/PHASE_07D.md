# KURO Phase 7D — App launch and Amazon hand-off reliability

## Fixes

- App command extraction is case-insensitive, so `Open Amazon`, `OPEN Amazon` and `open Amazon` extract the same target.
- Exact launcher labels are tried first. The explicit `Amazon` alias can resolve to the installed Amazon Shopping launcher entry, without matching Prime Video.
- For approved Amazon HTTPS search links, KURO tries the installed Amazon Shopping package first. If that package cannot handle the URL, the standard Android HTTPS handler is tried as a fallback.
- URL safety validation remains in place: HTTPS only, no embedded credentials, no unusual ports, bounded URL length, no control characters or backslashes.
- Product search phrases remove a trailing instruction such as `show me that`, while retaining product attributes such as `8K polling rate` and converting a budget such as `under 8K` into `under 8,000`.

## Regression tests

- Case-insensitive app command extraction.
- Amazon alias resolution and Prime Video exclusion.
- HTTPS extraction.
- Compound gaming-keyboard query parsing.
- Existing device, shopping and safety routing tests.

## Expected Android behaviour

- `Open Amazon` launches the installed Amazon Shopping app when the app is exposed as a launcher app.
- An approved search hand-off targets Amazon Shopping where Android accepts that web URL. If it does not, KURO falls back to the normal HTTPS handler.
- KURO may remain in Android's recent-apps/background task list after another app is launched. That is normal Android activity behaviour, not proof that the hand-off failed.

## Limits

Android does not guarantee that an installed marketplace app will accept every HTTPS URL as an in-app deep link. If Amazon declines the URL, the browser fallback is expected. The app cannot guarantee Amazon's own search results, listing availability or loading time.

 
## Repository audit follow-up

- The command parser now removes trailing presentation wording such as “show me that” while retaining search attributes.
- Amazon app alias resolution and case-insensitive app extraction are covered by unit tests.
- The local Coding workspace now supports C# consistently with its declared `Program.cs` entry-point detection.
