/**************************************************************************/
/*  jolt_rollback_3d.h                                                    */
/**************************************************************************/
/*                         This file is part of:                          */
/*                             GODOT ENGINE                               */
/*                        https://godotengine.org                         */
/**************************************************************************/
/* Copyright (c) 2014-present Godot Engine contributors (see AUTHORS.md). */
/* Copyright (c) 2007-2014 Juan Linietsky, Ariel Manzur.                  */
/*                                                                        */
/* Permission is hereby granted, free of charge, to any person obtaining  */
/* a copy of this software and associated documentation files (the        */
/* "Software"), to deal in the Software without restriction, including    */
/* without limitation the rights to use, copy, modify, merge, publish,    */
/* distribute, sublicense, and/or sell copies of the Software, and to     */
/* permit persons to whom the Software is furnished to do so, subject to  */
/* the following conditions:                                              */
/*                                                                        */
/* The above copyright notice and this permission notice shall be         */
/* included in all copies or substantial portions of the Software.        */
/*                                                                        */
/* THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND,        */
/* EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF     */
/* MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. */
/* IN NO EVENT SHALL THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY   */
/* CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF CONTRACT,   */
/* TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE      */
/* SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.                 */
/**************************************************************************/

#pragma once

#include "core/variant/variant.h"

class JoltSpace3D;

// EGP rollback for one 3D space (PLAN-B 6.9, PLAN-C D4), the same format as the 2D server's.
//
// A snapshot is Jolt's saved state (PhysicsSystem::SaveState with EStateRecorderState::All, which also holds the soft
// body vertices), the adapter state Jolt does not hold (each object's and the contact listener's
// `save_rollback_state`) and a topology stamp, in this little-endian layout:
//
//   magic "EGPJ3D1\0" | uint32 format version | uint32 0 | uint64 topology stamp | uint64 Jolt size J |
//   uint64 adapter size A | J bytes of Jolt state | A bytes of adapter state | uint64 checksum
//
// The checksum is the first 8 bytes (little-endian) of the SHA-256 of everything before it. The stamp covers the
// space, its objects (RID, Jolt body ID, mode, layers, shapes and their data, soft body vertex counts) and its joints,
// so it is only meaningful in the process that made the snapshot: a snapshot rolls back the same space and is not sent
// to a peer. Peers compare `state_hash` instead.
namespace JoltRollback3D {

// Empty if the space is stepping.
PackedByteArray snapshot(JoltSpace3D &p_space);

// Puts the space back into the state of `p_bytes`. Returns false without restoring anything if the bytes are not a
// snapshot of this space's current topology (another space, an object or joint added or removed, a shape, mode or
// layer changed), are damaged, or the space is stepping, and also if an object refuses its part (the state from before
// is written back; only if that fails too is the space left partly restored, with an error). Once the bytes pass
// their checksum, objects still waiting to join the space are added to it, as the next step would, even if the restore
// is then refused. No callback runs during the restore.
bool restore(JoltSpace3D &p_space, const PackedByteArray &p_bytes);

// First 8 bytes (little-endian) of the SHA-256 of the Jolt and adapter state, without the topology stamp. It holds no
// RIDs, pointers or object IDs, so two runs of the same simulation give the same hash, also between Windows and Linux
// (PLAN-B D9), when they make the same server calls in the same order. Objects are ordered by Jolt body ID, and Jolt
// reuses the IDs of freed bodies, so the frees must match as well as the creations.
uint64_t state_hash(JoltSpace3D &p_space);

} // namespace JoltRollback3D
