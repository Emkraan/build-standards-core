### Review card buttons and their guide

A review card shows its main decision and the everyday buttons. Rare, emergency and discussion buttons sit under one
"More actions" toggle in the same column (`components/CardActions.tsx`). A folded guide on the card names every button
the card shows, what the click does and when to click it.

The rows come from `lib/buttonGuide.ts`, built from the same facts that decide which buttons are drawn. A card never
explains a button it does not have, and a card with work running on it shows neither buttons nor a guide. When a card
gains a button, add its row in the same change. The guide replaces the prose note about the buttons on a pull request brief.
