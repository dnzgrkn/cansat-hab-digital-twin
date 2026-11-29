# Design Decisions

One entry per decision. Format: date, decision, reason, consequence, owner.

---

## 2026-11-27 — CAD in SolidWorks instead of FreeCAD

**Decision:** Use SolidWorks (.SLDPRT / .SLDASM) as the CAD tool.
**Reason:** Team modelling experience (Ege already works in SolidWorks).
**Consequence:** Native files require a SolidWorks licence; everyone else works from STEP/STL exports committed to `cad/exports/`.
**Owner:** Ege Tamsöz

---

## 2026-11-29 — CFD in SolidWorks Flow Simulation instead of OpenFOAM

**Decision:** Use SolidWorks Flow Simulation for aerodynamic / drag analysis.
**Reason:** Same tool chain as CAD; no new tool to learn.
**Owner:** Caner Kocabaş

---

## 2026-11-29 — FEA in SolidWorks Simulation instead of Salome + Elmer

**Decision:** Use SolidWorks Simulation for all structural and thermal FEA.
**Reason:** Learning Salome/Elmer from scratch would cost significant time; keeping analysis inside SolidWorks means the CAD geometry is in one place.
**Consequence:** FEA → Unity exchange format changed (see DATA_FORMATS v2, section 3.4): results are now nodal CSV tables instead of .vtu files.
**Owner:** Caner Kocabaş, Hüseyin Bilek

---

## 2026-11-29 — Project Chrono (deployment dynamics) is optional

**Decision:** Project Chrono simulation of panel/boom deployment dynamics is optional. If time is short, deployment is animated with keyframes directly in Unity.
**Owner:** Furkan Tagil, Ege Tamsöz

---

The Python descent model, flight software (SITL), Open MCT ground station and Unity XR pipeline are unchanged from the proposal.
