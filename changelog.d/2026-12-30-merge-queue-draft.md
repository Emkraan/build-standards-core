lanes: a draft pull request is refused before the merge queue is touched

- Fixed: an approval on a draft cancelled its auto merge request, resolved the owner's threads and then failed with the code host's wording. The enqueue now reads the draft state first, writes nothing and says the author has to mark it ready.
- Adoption risk: none. A draft could never enter the queue.
