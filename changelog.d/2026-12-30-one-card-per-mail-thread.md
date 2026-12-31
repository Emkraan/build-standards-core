opscenter: replies in one mail thread are one Action Center card

- Changed: several mails with files from one report on one subject make one card, keyed by the newest message. The card links the earlier messages, and the oldest open one sets the priority.
- Changed: resolving that card covers the earlier messages. Only a later message brings the thread back. Pruning a handled card removes its earlier messages too.
- Adoption risk: low. A thread with several open cards folds into its newest one on the next build. Chat files are unchanged.
