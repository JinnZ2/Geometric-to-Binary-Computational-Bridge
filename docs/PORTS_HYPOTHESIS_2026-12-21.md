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

## Addendum, same day: precision at the crossing, and where the "lost" part goes

The owner, voice, 2026-12-21, as saved:

```text
15:11  "pull out one of them, which you think there is a lossy channel and that there is information being
        lost. Can we analyze any of that through pulling it through the same kind of thing that we do with
        the study aperture to get down to the actual physics? Because the energy is not getting lost
        anywhere. It's not just like this error. Where's it going?"
15:12  "if you can find where the information is lost, uh, which pieces end up being lost, then you can see
        why and trace it back to where it is going. And partial reconstruction off of that is a gap that
        can be studied."
15:13  "show me how heat is considered uh, irreversible. If it's constructing as heat, then possibly that
        can be reconstructed as well because it's heat. If it's being reflected off, that creates ways of
        knowing that it's being reflected off, instead of just disappearing. So these things aren't
        necessarily irreversible."
15:15  "let's add that as a gap and possibility to explore with these ideas. As ways of minimizing loss
        across as well."
```

### G7. Exit ledger in place of one error term (PROPOSED)

```text
idea     energy at a crossing does not vanish; it exits by named routes. Replace "error" with a ledger
         per crossing, each row its own budget line (fields as in the error-budget table above):
exit     reflected        back toward the source; detectable on the source side
         absorbed->heat   local temperature rise; detectable by a thermal probe
         scattered        into other spatial modes; detectable off-axis
         rotated          into a polarization or mode the detector does not read (basis mismatch)
         transmitted-unread  arrives, but outside the detector's band, aperture or time window
rule     the rows plus what the detector read should close to what went in. What does not close is the
         gap to study, named, never folded into one noise number
test     stdlib: a simulated crossing with known exits; check that the ledger closes, and that an
         "error-only" readout hides which exit grew. Not run
```

### G8. Reflection and heat: reversible in principle vs recoverable in practice (open)

```text
owner    reflection and heat are not automatically irreversible: reflection can be traced; heat carries
         something of what made it (kept as the owner's reading, OBSERVED as her statement)
source   Adhikari, Spaeth, Kar, Baaske, Khatua, Orrit, "Photothermal Microscopy: Imaging the Optical
         Absorption of Single Nanoparticles and Single Molecules", ACS Nano 14(12):16414 (2020)
         doi 10.1021/acsnano.0c07638 · SECTION (first 100k characters of the PMC copy)
OBSERVED absorbed light heats the absorber; the temperature gradient forms a "thermal lens" read by a
         second probe beam. What survives in the heat signal per that source: absorbed power (absorption
         cross section can be estimated) and, by tuning the heating wavelength, the absorption spectrum
DERIVED  so heat keeps a lower-resolution copy: how much and at which wavelengths, not the full field
         (phase, direction). Which parts are recoverable is a measurement-access question to test per
         crossing, not a settled "irreversible"
open     where the line sits between "recoverable with a probe" and "spread past any practical probe"
         (second-law and Landauer framing) is VOID here: no source on that line was read for this note
```

### G9. Track the distribution, not each path: measure the crossing as a matrix (PROPOSED)

```text
source   Popoff, Lerosey, Carminati, Fink, Boccara, Gigan, "Measuring the Transmission Matrix in Optics:
         An Approach to the Study and Control of Light Propagation in Disordered Media", PRL 104, 100601
         (2010), arXiv 0910.5436 · FULL_TEXT
OBSERVED a phase-only light modulator plus interferometric camera measurement gave the transmission
         matrix (256 x 256 modes) of an opaque 80 um ZnO layer in about 3 minutes; with it they focused
         light through the layer and recovered a simple object placed before it ("regardless of the
         randomness of the medium"). Focus contrast measured 54 (41% of the predicted value for their
         setup)
OBSERVED their note: no total energy conservation holds for their matrix "as the transmission matrix
         measured is a small part of the whole scattering matrix". The measured part is one sub-block;
         the rest exits through modes they did not record. That is G7's exit ledger in matrix form
DERIVED  "scrambled" at a crossing can mean "transfer not yet measured". For a bridge crossing: send a
         known basis of inputs, record outputs, build the matrix, invert or conjugate it
gap      precondition the source states: the medium was stable over the measurement (minutes). A moving
         crossing (wind, vibration, temperature; see the Faraday drift terms above) needs re-measurement;
         how often is open. Stdlib test: a random complex matrix as the crossing, recover an input by
         conjugate transpose, report recovery vs number of measured modes. Not run
```

### G10. Partial reconstruction as its own measurement (open)

```text
idea     (owner) where pieces are lost, and which pieces, points to why and where they went; partial
         reconstruction from that is studyable
link     G7 names the exits; G9 recovers what the measured sub-block holds; what stays unrecoverable
         after both is the residue to study
use      the same three steps are a way to cut loss across a crossing: name the exit, measure it, choose
         a port pair or basis that keeps the parts that matter on the read side
form     the study-aperture move applied to a channel: what was measured, what was modeled, what
         was not read. Tagging as in study-aperture is PROPOSED, not set up
```
