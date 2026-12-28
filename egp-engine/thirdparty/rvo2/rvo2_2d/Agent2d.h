/*
 * Agent.h
 * RVO2 Library
 *
 * SPDX-FileCopyrightText: 2008 University of North Carolina at Chapel Hill
 * SPDX-License-Identifier: Apache-2.0
 *
 * Licensed under the Apache License, Version 2.0 (the "License");
 * you may not use this file except in compliance with the License.
 * You may obtain a copy of the License at
 *
 *     https://www.apache.org/licenses/LICENSE-2.0
 *
 * Unless required by applicable law or agreed to in writing, software
 * distributed under the License is distributed on an "AS IS" BASIS,
 * WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
 * See the License for the specific language governing permissions and
 * limitations under the License.
 *
 * Please send all bug reports to <geom@cs.unc.edu>.
 *
 * The authors may be contacted via:
 *
 * Jur van den Berg, Stephen J. Guy, Jamie Snape, Ming C. Lin, Dinesh Manocha
 * Dept. of Computer Science
 * 201 S. Columbia St.
 * Frederick P. Brooks, Jr. Computer Science Bldg.
 * Chapel Hill, N.C. 27599-3175
 * United States of America
 *
 * <https://gamma.cs.unc.edu/RVO2/>
 */

// Modified for EGP navigation and simultaneous 2D and 3D use.

#ifndef RVO_AGENT_H_
#define RVO_AGENT_H_

/**
 * @file  Agent2d.h
 * @brief Declares the Agent2D class.
 */

#include <cstddef>
#include <cstdint>
#include <utility>
#include <vector>

#include "RVOSimulator2d.h"

#include "Line2d.h"
#include "Definitions.h"

namespace RVO2D {
class KdTree2D;
class Obstacle2D;

/**
 * @brief Defines an agent in the simulation.
 */
class Agent2D {
 public:
  /**
   * @brief Constructs an agent instance.
   */
  Agent2D();

  /**
   * @brief Destroys this agent instance.
   */
  ~Agent2D();

  /**
   * @brief     Computes the neighbors of this agent.
   * @param[in] sim The active navigation simulator.
   */
  void computeNeighbors(RVOSimulator2D *sim);

  /**
   * @brief     Computes the new velocity of this agent.
   * @param[in] sim The active navigation simulator.
   */
  void computeNewVelocity(RVOSimulator2D *sim);

  /**
   * @brief          Inserts an agent neighbor into the set of neighbors of this
   *                 agent.
   * @param[in]      agent   A pointer to the agent to be inserted.
   * @param[in, out] rangeSq The squared range around this agent.
   */
  void insertAgentNeighbor(const Agent2D *agent,
                           float &rangeSq); /* NOLINT(runtime/references) */

  /**
   * @brief          Inserts a static obstacle neighbor into the set of
   *                 neighbors of this agent.
   * @param[in]      obstacle The number of the static obstacle to be inserted.
   * @param[in, out] rangeSq  The squared range around this agent.
   */
  void insertObstacleNeighbor(const Obstacle2D *obstacle, float rangeSq);

  /**
   * @brief     Updates the two-dimensional position and two-dimensional
   *            velocity of this agent.
   * @param[in] sim The active navigation simulator.
   */
  void update(RVOSimulator2D *sim);

  std::vector<std::pair<float, const Agent2D *> > agentNeighbors_;
  std::vector<std::pair<float, const Obstacle2D *> > obstacleNeighbors_;
  std::vector<Line> orcaLines_;
  Vector2 newVelocity_;
  Vector2 position_;
  Vector2 prefVelocity_;
  Vector2 velocity_;
  float elevation_ = 0.0F;
  float height_ = 0.0F;
  std::uint32_t avoidance_layers_ = 1U;
  std::uint32_t avoidance_mask_ = 1U;
  float avoidance_priority_ = 1.0F;
  std::size_t id_;
  std::size_t maxNeighbors_;
  float maxSpeed_;
  float neighborDist_;
  float radius_;
  float timeHorizon_;
  float timeHorizonObst_;

  friend class KdTree2D;
  friend class RVOSimulator2D;
};
bool linearProgram1(const std::vector<Line> &lines, std::size_t lineNo, float radius,
                    const Vector2 &optVelocity, bool directionOpt, Vector2 &result);
std::size_t linearProgram2(const std::vector<Line> &lines, float radius,
                           const Vector2 &optVelocity, bool directionOpt, Vector2 &result);
void linearProgram3(const std::vector<Line> &lines, std::size_t numObstLines,
                    std::size_t beginLine, float radius, Vector2 &result);
} /* namespace RVO2D */

#endif /* RVO_AGENT_H_ */
