// Copyright 2009-2021 Intel Corporation
// SPDX-License-Identifier: Apache-2.0

#include "accelset.h"
#include "scene.h"

namespace embree
{
  AccelSet::AccelSet (Device* device_, Geometry::GType gtype_, size_t numItems, size_t numTimeSteps_) 
    : Geometry(device_,gtype_,(unsigned int)numItems,(unsigned int)numTimeSteps_), boundsFunc(nullptr) {}

  AccelSet::IntersectorN::IntersectorN (ErrorFunc error) 
    : intersect((IntersectFuncN)error), occluded((OccludedFuncN)error), name(nullptr) {}
  
  AccelSet::IntersectorN::IntersectorN (IntersectFuncN intersect_, OccludedFuncN occluded_, const char* name_)
    : intersect(intersect_), occluded(occluded_), name(name_) {}
}
