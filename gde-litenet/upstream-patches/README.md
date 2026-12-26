# Patches for LiteEntitySystem

The submodule stays at its pin (1.3.0, `81d047a`). The build applies these patches to a copy and ships the
`LiteEntitySystem.dll` built from it (`litenet_patch` in `egp-tools/xmake/managed/metadata.py`). The build
stops if a patch does not apply or changes nothing, or if the package and the pinned sources name
different versions.

`0001-free-destroyed-entities.patch` replaces the earlier `packaging/liteentity-reset` overlay, which the
move to Xmake left unused.

From the earlier patch:

- A client reset frees the destroyed replicas that still wait for removal.
- A server with players queues a destroyed entity, so that it is freed once every player has confirmed it.

New:

- The first player to join after none no longer drops the destroyed entities that still wait.
- An entity destroyed with no players, and an AI controller, give their id and state back.
- Freeing is one method, used by all of these paths.
- A server reset gives every id and state back.
- Entities added after a server reset are in the lists again, so a joining player gets them and the next reset
  removes them.
- A free drops the construct message that still waits for the entity (it would crash the next tick).
- An entity destroyed while it is being created leaves the server's size count right.

Calls on a destroyed entity: the client logs `Entity is null` and skips them, as in upstream. They cannot
reach the next owner of the id, because they are queued before its creation message.

When ids are used again: with players, only after each of them has confirmed a state from the destroy or
later. With no players, at once, as nobody holds the entity. AI controllers, at once: they are never sent
to clients. A reused id gets the next version number, so an old reference does not reach the new entity.
The version is one byte and repeats after 256 uses of one id.

`0002-confirm-without-controller.patch`: the server did not record what a player without a controller (a
spectator, a lobby) had received, unless an input arrived late or twice. On a good line every message stayed
queued for that player, a full resync was forced every `PlayerResyncTimeout`, and the resync ran the old
messages again. That logged `Entity is null: N. RPCId: 3`, and an old destroy could remove the newer entity
that had the id by then.

`0003-keep-changes-across-a-resync.patch`: a full resync lost changes. The client confirms a state when it
receives it and applies it a little later; a resync threw the waiting states away, and the server does not
send their changes again. A destroyed entity stayed, or a value stayed old.

- The client applies the waiting states first, then the baseline. No change to what is sent.
- Calls the baseline repeats that are already applied do not run again (this logged `Entity is null`).
- After a baseline the server waits for an input sent after the client got it. An older one started the diffs
  while the baseline was still on its way, and the baseline then undid them.
- Game code runs while the waiting states are applied. An error in it is logged there, and the baseline is
  still read.

Test: `../tests/entity-removal`.
