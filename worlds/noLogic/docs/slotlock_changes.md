# Slotlock.GG changes to No Logic

No Logic is by Z11Coding (MIT License), from the
[No-Logic-1 release](https://github.com/Z11Coding/FNFArchipelago/releases/tag/No-Logic-1) (world version 1.4.2).
Slotlock.GG bundles it for the lobby "No logic" setting, with these changes:

- Importing the world no longer sets `MultiServer.load_server_cert = None`. The website's room hosters load every
  bundled world, and that line turned off the certificate loading their secure connections use.
- Generation no longer asks for confirmation on the console (`--allow-no-logic`, and again for incompatible games).
  Adding a No Logic slot is the confirmation; the warnings are still logged.
- Item and location IDs no longer depend on the YAML files in the Players folder when the world is imported. Each
  player's progression item has the ID `100000 + slot`, its shard item `150000 + slot`, and the names with the
  players' names, along with the "Copy of ..." locations, are added to the data package of each generation.
  Before, a process with no Players folder registered 200,000 placeholder items and 100,000 locations.
- The website only loads worlds whose web settings list tutorials, so `NoLogicWeb` gets an empty list.
