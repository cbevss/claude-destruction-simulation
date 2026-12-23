# Sources

Every row was opened on the date shown. Numbers marked "measured here" in the other reference files come from experiments in Blender 5.3.1 on Windows 11, not from these pages.

| Source | URL | Version or date of the source | Used for | Checked |
|---|---|---|---|---|
| Blender Manual source: rigid body world | https://projects.blender.org/blender/blender-manual/raw/branch/main/manual/physics/rigid_body/world.rst | main branch | World settings, cache and baking, saving before baking | 2026-12-22 |
| Blender Manual source: rigid body constraints | https://projects.blender.org/blender/blender-manual/raw/branch/main/manual/physics/rigid_body/constraints/introduction.rst | main branch | Enabled, Breakable, Threshold as an impulse, per-constraint iterations | 2026-12-22 |
| Blender Manual source: rigid body settings | https://projects.blender.org/blender/blender-manual/raw/branch/main/manual/physics/rigid_body/properties/settings.rst | main branch | Dynamic and Animated options | 2026-12-22 |
| Blender Manual source: collisions | https://projects.blender.org/blender/blender-manual/raw/branch/main/manual/physics/rigid_body/properties/collisions.rst | main branch | Collision shapes, margin embedding, mesh source | 2026-12-22 |
| Blender Manual source: rigid body tips | https://projects.blender.org/blender/blender-manual/raw/branch/main/manual/physics/rigid_body/tips.rst | main branch | Substeps, small objects, mesh shapes | 2026-12-22 |
| Blender source: rigidbody.cc | https://projects.blender.org/blender/blender/raw/branch/main/source/blender/blenkernel/intern/rigidbody.cc | main branch | Substep length from fps and time scale, kinematic interpolation, hull margin, constraint setup | 2026-12-22 |
| Blender source: rb_bullet_api.cpp | https://projects.blender.org/blender/blender/raw/branch/main/intern/rigidbody/rb_bullet_api.cpp | main branch | How threshold, enabled state and convex hulls reach Bullet | 2026-12-22 |
| Blender source: rna_rigidbody.cc | https://projects.blender.org/blender/blender/raw/branch/blender-v4.2-release/source/blender/makesrna/intern/rna_rigidbody.cc | 4.2 release branch | Property names, margin default, minimum mass | 2026-12-22 |
| Bullet: sequential impulse constraint solver | https://raw.githubusercontent.com/bulletphysics/bullet3/master/src/BulletDynamics/ConstraintSolver/btSequentialImpulseConstraintSolver.cpp | master branch | A constraint is disabled when its applied impulse reaches the threshold | 2026-12-22 |
| Blender source: bmesh operator definitions | https://projects.blender.org/blender/blender/raw/branch/main/source/blender/bmesh/intern/bmesh_opdefines.cc | main branch | bisect_plane and fill operator parameters | 2026-12-22 |
| SideFX Houdini documentation: constraints | https://www.sidefx.com/docs/houdini/destruction/constraints.html | current | Constraint network practice: glue strength, force and distance breaking | 2026-12-22 |
| Voro++: about | https://math.lbl.gov/voro++/about.html | current | Cell-by-cell construction by bisector plane cuts | 2026-12-22 |
| NVIDIA Blast SDK: low level API guide | https://docs.omniverse.nvidia.com/kit/docs/blast-sdk/latest/docs/api/api_ll_users_guide.html | latest | Bond model: area, centroid, normal, support graph, world bonds | 2026-12-22 |
