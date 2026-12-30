engine: a handled item returns when its conversation moves on

- Fixed: an item the owner resolved stayed hidden when a new message arrived and the analysis kept the same key. It now returns under a recurrence id, a Resolve on it sticks, and the next message brings it back again.
- Fixed: any message in a 1:1 chat brought back every handled item of that chat. Only a message that names the item's ticket or shares its topic does now, and a later decision on the same topic keeps it hidden.
- Changed: the routing report keeps the last 30 messages of a 1:1 chat (300 characters each) as `msgs`.
- Adoption risk: low. No setting changes. A message with no readable text still shows the item.
