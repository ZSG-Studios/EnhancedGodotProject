#pragma once

#include "box3d/box3d.h"

// Box3D removed the maxSpeed argument from b3Shape_ApplyWind. EGP keeps max_speed
// in its API, so the cap is applied here: the wind is reduced until its speed
// relative to the body is at most max_speed. A spinning body is capped against its
// centre of mass velocity, not against each surface.
inline void box3d_apply_wind(b3ShapeId shape, b3Vec3 wind, float drag, float lift, float max_speed, bool wake) {
	if (!b3IsValidFloat(max_speed)) {
		return;
	}
	const b3Vec3 carried = b3MulSV(drag, b3Body_GetLinearVelocity(b3Shape_GetBody(shape)));
	float speed;
	const b3Vec3 direction = b3GetLengthAndNormalize(&speed, b3Sub(wind, carried));
	if (speed > max_speed) {
		wind = b3MulAdd(carried, b3MaxFloat(max_speed, 0.0f), direction);
	}
	b3Shape_ApplyWind(shape, wind, drag, lift, wake);
}
