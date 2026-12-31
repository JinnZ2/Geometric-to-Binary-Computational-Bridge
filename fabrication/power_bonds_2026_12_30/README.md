# Power bonds, a one-way state, damage, chemistry and a time step

Dated folder: 2026-12-30. Status: PROPOSED. Draft. Wired into nothing.

Written by: Research Engineer (Perplexity). Model: Claude Fable 5.2 (self-report).
Asked for by: the owner, through a work page written by Claude on 2026-12-30.
Review: the page's writer and this agent report the same model family. Neither
is an outside check on the other. A different family reads this before it merges.

No existing file is changed. Nothing in this folder is imported by the IR, the
lowering pass, the smoke runner, CI or the claim ledger. It mints no claim IDs.

2026-12-31 note by Research Engineer (Amazon Ergo 1.0, self-report): the
paragraph above and "CI does not run this file" below were true of the frozen
120 head 9a89781. This new draft adds CI steps for both 119 and 120, terminal
time handling, per-step cancellation checks, and an explicit inter-node
sampling blind spot. The old counts stay as the 2026-12-30 record.

## What is here

Five parts, built in this order. Each has cases with a known answer and cases
broken on purpose that its check has to catch.

- a. `pairs.py` and `units.py`: bond pairs whose product is a watt in every
  medium, with a units check. The old pairs are kept beside them, with the
  conversion.
- b. `one_way.py`: a state that can stand still or grow and never shrinks.
- c. `damage.py`: crack driving force times new crack area a second, one way,
  and an elastic store that softens as the crack grows.
- d. `chemical.py`: an ideal mixture as a store, a reaction, and the tie
  between forward and reverse rates.
- e. `network.py`: a small network, its dx/dt written out as text, a fixed
  Runge-Kutta step, and an energy ledger checked at every step.
- `cases.py`: the networks the checks run, and the broken ones.
- `run_checks.py`: runs a to e in order and stops at the first part that fails.

## Run it

From the repository root:

```
python -m fabrication.power_bonds_2026_12_30.run_checks
```

Last run by the writer: 2026-12-30, Python 3.14.8. All five parts pass:
34 known-answer cases, 18 broken-on-purpose cases caught. About 5 seconds.
CI does not run this file.

2026-12-31 note: CI now runs this file and the 119 suite. The new run has
39 known-answer cases and 19 broken-on-purpose cases caught, including the
new endpoint and cancellation cases. One known case intentionally shows
that a 1 J pulse between Runge-Kutta samples gets through the sampler.

Beyond the 18 built-in broken cases, 14 single-line faults were put into the
real parts by hand, one at a time (a sign flipped, a one-half dropped, a heat
term removed, a wrong stage in the stepper). The run stopped with a failure
on all 14. That script is not in this folder.

## Part a: the pairs

Read with units, the seven pairs in the table at the top of
`fabrication/substrate_ir.py` multiply out as follows.

- electrical: current times voltage. Watts.
- mechanical: force times velocity. Watts.
- acoustic: volume flow times pressure. Watts.
- fluidic: mass flow times pressure. Watts times kg/m^3. Not power.
- optical: photon flux times field amplitude. V/(m s). Not power.
- magnetic: flux times MMF. Joules: an energy, with no time in it. Not power.
- thermal: heat flow times temperature difference. Watts times kelvin. Not power.

Three of seven are power. A part that adds watts across media needs all of
them to be. The pairs used here:

- electrical: voltage times current. Unchanged.
- mechanical: force times velocity. Unchanged product.
- acoustic: pressure times volume flow. Unchanged.
- fluidic: pressure times volume flow. Conversion: volume flow = mass flow / density.
- optical: photon energy times photon flux. Conversion: photon energy =
  h c / wavelength, one wavelength at a time. Field amplitude is not a partner
  in a product: power goes as its square, and needs beam area and index.
- magnetic: MMF times the RATE of flux. Flux itself becomes the stored state,
  and a reluctance then stores energy, Rm flux^2 / 2.
- thermal: temperature times entropy flow. Conversion: entropy flow =
  heat flow / absolute temperature at that port. Conduction carries all the
  heat through and MAKES entropy: q (1/T_cold - 1/T_hot).
- chemical: chemical potential (J/mol) times molar flow (mol/s). A reaction
  uses affinity times rate of reaction.
- damage: crack driving force (J/m^2) times new crack area a second (m^2/s).

The old pairs still do their job for ratios inside one medium: an impedance
ratio, a flux split, a steady temperature rise. `ratio_examples()` works three
such ratios both ways and gets the same numbers.

Limit of the units check: counts (photons, turns) carry no unit, so it cannot
tell a photon rate from any other "per second".

## Parts b and c: damage

A one-way state has two guards. The growth law returns zero for a drive at or
below zero. The state itself refuses any rate or step that would lower it and
records a fault. A healing rate sent to a one-way state is reported, not
quietly clipped. Healing friction is a different part and is not built here.

The crack driving force G is not a free input. It is the slope of the elastic
store's energy against crack area at fixed opening. The store softens when its
compliance rises with crack length. Closed forms checked: the two-arm split
beam at held force and at held opening, the length at which a crack stops, the
opening below which it stands still, and the energy balance in both cases.

Not settled here: where the released energy goes. This part sends all of it
to heat. In a real solid some stays in the new surfaces and in worked metal.
In fatigue of metals the heat per new area is expected to come mostly from
repeated plastic work near the tip, which G does not count; that statement
was not checked against a source here. A network for that case would need its
heat per new area as an input. PROPOSED, not shown.

## Part d: chemistry

The store is an ideal mixture with constant heat capacities. Its state is its
entropy and the amounts. Temperature and every chemical potential are slopes
of one energy function, H(S, n), and the check confirms that by finite
difference. A reaction A <-> B hands the power affinity times rate back to the
same mixture as entropy made. The heat of reaction is not put in by hand: an
insulated run warms by (heat of reaction) / (heat capacity) on its own.

The reverse rate is tied to the forward rate by the equilibrium constant.
With the tie cut, the energy ledger still balances and only the entropy check
sees the fault. That case is in the checks on purpose.

One known number from outside: hydrogen and oxygen to liquid water,
237.13 kJ/mol over 2 electrons, gives 1.229 V. Both values are from memory of
standard tables and were not looked up for this folder.

## Part e: the ledger

At every step:

```
power in = stored + out + lost
```

- in: power from a source outside the network
- out: power handed to a load outside
- lost: heat leaving to the surroundings
- stored: sum over stores of effort times the rate of its state

A part that dissipates sends its heat to a heat store inside the network (then
it is stored, as entropy at that store's temperature) or straight out (then it
is lost). With it run three more checks: no part makes negative entropy, no
part pushes a one-way state down, and each store's stated efforts are the
slopes of its own energy function. A fifth check is on the stepper: over each
step the change in stored energy has to match the integral of in - out - lost,
or the step is reported as too coarse.

What the ledger cannot see: a number that is wrong the same way in a part's
rate and in its power claim; a store whose energy function and efforts are
wrong together; whether any part describes a real material.

## Which gaps in Rosetta-Shape-Core PR 67 this covers

PR 67 (https://github.com/JinnZ2/Rosetta-Shape-Core/pull/67, head d840b32,
still a draft waiting for review) is left as it is. Its `ontology/` and `src/`
were searched by word on 2026-12-30. A word search can miss an equation
written under another name.

Covered here, not found there:

- a crack driving force and a growth law (no hit for fracture, Griffith or
  energy release)
- a one-way damage state, and a store that softens with it (no hit)
- a heat balance WITH a source: its heat equation is marked safe only with
  "no heat source inside". Here it is one lump, not a field
- terms that carry power from one medium to another and keep the total
  (no hit for cross terms)
- affinity times rate, and the tie between reverse rate and equilibrium
  constant (no hit for either). PR 67 does have the Arrhenius rate, mass
  action, and chemical potential as the drive for diffusion

Not covered here:

- creep (PR 67 has one Maxwell line; nothing here)
- healing friction
- freezing in pores
- growth of electrical breakdown
- the thermoelastic term (heating and cooling with elastic strain)
- wear: named with units only, no part built
- anything spread in space. Every part here is a lump

## Found in existing files, not fixed

1. `fabrication/substrate_ir.py`, table in the docstring: four of the seven
   pairs do not multiply to power (list above).
2. Same table, mechanical row: flow is force and effort is velocity.
   `fabrication/backends/mechanical.py` has effort = F and flow = v.
3. `fabrication/substrate_ir.py`, the entry for ("magnetic", "dissipate"):
   reluctance is filed as a part that dissipates. With flux as the flow it sits
   where a resistance sits. It loses nothing; it stores.
4. `fabrication/temperature.py`: its audit header lists five open items. They
   were read. Nothing in this folder imports that file.

## What this does not show

- That any part describes a real material. Every number in the cases is made
  up, and no test record is used.
- That one set of symbols describes every kind of failure. Five parts were
  built and each was checked against its own known answers. No more is claimed.
- That the pairs here are the only right choice. For light, a wave pair
  (electric field times magnetic field times area) would also be power.
- Anything about stiff or large networks. The stepper is a plain fixed step.

## What would show it wrong

- A known closed-form case, within the limits stated in each file, where
  `run_checks.py` passes and the number is wrong.
- A network built from these parts that breaks energy conservation or makes
  negative entropy while every check stays quiet.
- A pair in the new table whose product, read with correct units, is not a watt.

License: CC0.
