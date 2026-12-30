opscenter: review cards say what each button does

- Added: `components/CardActions.tsx` and `lib/buttonGuide.ts`. Every review card that needs a decision carries a folded guide with one row per button it shows: what the click does and when to click it.
- Changed: the discussion button and the emergency merge sit under a "More actions" toggle on the platform, team and repository review cards. The main decision stays visible.
- Changed: a pull request brief shows the guide in place of its prose note about the buttons.
- Adoption risk: low. No route, setting or stored data changes. A consumer that tests for the discussion button on the card must open "More actions" first.
