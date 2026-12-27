opscenter: the app and the kit install a patched es-toolkit

- Changed: `opscenter/app` and `opscenter/kit` override `es-toolkit` to 1.53.1, the first release with the fix for
  GHSA-mc5p-3gj7-h877. It comes in only through `recharts`, whose newest release still accepts older versions, so
  updating `recharts` does not move it. The lock files held 1.53.0 and 1.52.0.
- Adoption risk: low. No source change; the version stays inside the range `recharts` asks for.
