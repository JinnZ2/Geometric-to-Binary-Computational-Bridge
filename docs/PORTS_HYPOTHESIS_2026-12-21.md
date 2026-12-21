# Constraint ports and medium-crossing connectors (hypothesis, 2026-12-21)

written by: Claude (claude-opus-5-5, self-report) · from the owner's voice call · 2026-12-21
status: PROPOSED. Hypothesis with gaps marked open. No claim, no code change. The core bridge stays as is.
Co-authored, CC0.

## The owner's words (voice, 2026-12-21, as saved)

```text
15:08  "the bridge can go in four different parallels for different kind of constraints"
15:08  "That might not need to necessarily to be updated. But to have four or five different kinds of
        opportunities to branch in as well, with a connector, across all of them, as different kinds of
        constraints. So if the bridge is operating across visual, let's say SOS signatures, then it still
        would operate as a bridge, but it would be connected under like an analog."
15:09  "if you're using a magnetic bridge, and yet the communication path towards magnetic bridge happens
        to be optical, because that is the only availability for a connection point between there and
        the bridge. It might be an interesting thing to explore."
15:10  "there are going to be times and positions where the sensor itself is communicating the magnetic
        bridge, but the only way for it to communicate to something else is either through visual or
        through some other medium."
15:10  "Right. Let's add that."  (to the error-budget note below)
```

## Shape

```text
                      core bridge (unchanged: geometry -> state -> binary)
                                       |
            +-----------+-----------+--+--------+-----------+
            |           |           |           |           |
         PORT-V      PORT-S      PORT-A      PORT-M      PORT-O
         visual      signal      acoustic    magnetic    optical
         (shape      (pattern    (sound_     (magnetic_  (light_
          seen)       in time,    encoder)    encoder)    encoder)
                      e.g. SOS)
            \___________\___________\_____ CONNECTOR _____/___________/
                         same shape = one address ("analog")
                         every crossing carries its own error budget
```

```text
PORT        a branch where the bridge runs under one medium's constraints (bandwidth, range, line of
            sight, noise floor, power). Existing encoders that could anchor ports, by name only:
            bridges/light_encoder.py, bridges/magnetic_encoder.py, bridges/sound_encoder.py.
            Visual and signal (time-pattern) ports: no encoder named yet. VOID.
ADDRESS     the shape, not the medium. The same geometric state read through two ports should land on
            one address. "Analog" in the owner's sense: the same form carried in another medium.
CONNECTOR   the crossing between two ports. It holds the address and a budget.
```

## Worked case (owner's)

```text
sensor --(magnetic state)--> PORT-M ==crossing==> PORT-O --(optical path)--> receiver
why       the only connection point available from the sensor's position is optical
question  what part of the magnetic state survives the crossing to optical, and what goes VOID?
```

## Error budget per connector (PROPOSED design note, not observed)

```text
field          meaning
from, to       port pair (e.g. M -> O)
carried        state components that survive the crossing (per bit / per component)
lost           components that do not cross: mark VOID, never zero
added_noise    the new medium's own noise, named by source
drift          terms that move with temperature, vibration, alignment
budget         carried / sent, with the rule used to count it
status         OBSERVED (measured) | DERIVED (from a source's numbers) | PROPOSED | VOID
```

## Precedent to check against (one source read today)

```text
source   Mihailovic & Petricevic, "Fiber Optic Sensors Based on the Faraday Effect", Sensors 21(19):6564,
         2021-09-30 · SECTION (PMC copy)
what     the Faraday effect rotates light polarization in proportion to a magnetic field, so a magnetic
         state can be read on an optical path. This is the M -> O crossing in the worked case.
budget terms named in that source (OBSERVED there, not here):
         - Verdet constant falls with temperature; two-wavelength compensation cut output change from
           18% to 0.7% over -20 to 100 C
         - linear birefringence in coiled fibre, temperature dependent
         - vibration: "the main source of error" for intrinsic current sensors
         - light-source intensity noise "can mask the useful signal entirely"
         - conductor position: up to 4% change in modulation depth
         - minimum detectable field 1.2 uT (ferrofluid) to 58.3 uT (Cd0.57Mn0.43Te), material dependent
DERIVED  those six lines are a ready template for one connector's drift / added_noise / lost fields.
```

## Gaps (open)

```text
G1  which constraints define each port (range, line of sight, bandwidth, power, noise floor)? VOID.
G2  is the address truly medium-free? Test: encode one shape, read it through two ports, compare
    addresses. Stdlib-feasible with simulated noise. Not run.
G3  budgets for crossings other than M -> O (A -> O, S -> V, M -> A): no source read. VOID.
G4  chains: does a budget compose (M -> O -> V)? Product of carried fractions, or worse? Open.
G5  visual and signal ports have no encoder. What counts as a "shape" in an SOS-style time pattern? Open.
G6  how this joins CLAIM_SCHEMA: a crossing could carry its budget as fields on the claim. PROPOSED.
```
