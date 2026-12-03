# Jeff, Black Holing Scyther and Grey — new fighters for the WOTU Coco mod

## v26.2 Impossible poo bug fixes

The CPU on Impossible poo could get stuck or go haywire in real fights. Fixed:
- **Stuck guarding for ever.** Long-lived powers near it (turrets, minions, wind and fire
  walls, trees, spell circles) and long wind-ups that never came made it guard and never
  attack. Now a power that isn't flying only counts while it touches. If it guards for 40 frames
  (2/3 s) with nothing landing on its guard, it stops guarding and attacks. Real strings,
  whose hits keep landing on its guard, are still guarded all the way.
- **Ultimate spam.** Since v26.1 its mana refilled to a full bar, and our fighters' CPUs (Jeff,
  Scyther, Grey, Emerald) fire their ultimate on any power press with a full bar.
  For Jeff that meant a K.O. cinematic every few seconds. The refill now stops one short of a
  full bar, and their ultimate can come at most every 30 seconds.
- **Bunny hopping.** It jumped away from unguardable hits every frame. Now it backs off and
  jumps once.
- **Twitching** left and right when you're right above or below it. Now it just attacks.
- A missed guard is now a short lapse (12 frames), not a whole string left unguarded.
- It no longer waits for ever in front of an attack that never ends (at most 3/4 s).
- Powers a little less often: every 2/3 s at most (was 1/2 s).

All of v26.1's difficulty stays: 97% guard with no delay, button reading, double damage dealt and
half taken, fast guard and mana refill.

## v26.1 Impossible poo: way harder

- **It guards 97 times in 100 instead of 9 in 10, with no reaction delay.** It also reads your
  buttons: an attack or power you press in reach is guarded on that same frame, before your
  attack even starts.
- **Damage edge doubled:** its hits now take **twice** the HP, and your hits on it take **half**
  (was +35% / -30%).
- **Its guard comes back four times as fast.** It has 7 guard points, and each guarded hit uses
  one. They now return every 10 frames instead of every 40, so breaking its guard takes a fast,
  long string.
- **Its mana refills by itself**, 30 a second (Mana Regen's speed), and it uses its powers
  more often. Its bar isn't kept permanently full, because our fighters' CPUs fire their ultimate
  on any power press with a full bar.
- It ends combos with its second power after 4 hits instead of 6.

## v26 Impossible poo (CPU difficulty)

- **New CPU difficulty: Impossible poo**, after Very Hard. The difficulty button now goes
  Easy → Normal → Hard → Very Hard → **Impossible poo** → Easy. On Impossible poo the button
  says so in pulsing red, and the match setup shows five red marks where Very Hard has four.
  The choice is saved like the others.
- **How the CPU plays on Impossible poo.** It still runs the game's own Very Hard brain, then
  sets its buttons again, using the same buttons a player has. So it works with every fighter:
  the stock ones, the Creator's, and ours.
  - It guards the moment you start an attack in reach, or when one of your hitboxes or powers
    is about to touch it. It does this 9 times out of 10, within a few frames.
  - It jumps or backs off from attacks that can't be guarded, and from anything once its guard
    is broken.
  - It doesn't swing into your attacks. It waits for the gap, then punishes.
  - It keeps its combos going and ends long ones with its second power.
  - When you're knocked down it stands over you and hits you as you get up.
  - It fires its powers at range when you charge, when you're open, or right after your attack.
  - It charges mana when it's far away and safe.
- **Damage edge.** Its hits take 35% more HP, and your hits take 30% less from it. This only
  applies between that CPU and a player on this phone, never below at least 1 damage.
- Everything else counts as Very Hard: rewards, game modes and so on.
- Online nothing changes.

## v25.2 Shared Infinite Mana online

- **Infinite Mana now works online as a shared rule:** when both players have this mod with
  Infinite Mana switched on, **both** fighters get infinite mana in that match. It only switches
  on when the two phones have agreed on it.
- **How the phones agree:** at the start of an online match, phones with the switch on exchange
  small messages over the match's own connection. They agree on a start tick about 5 seconds in;
  from then on both phones top up both fighters' mana on the same game ticks, so the two phones
  stay in sync. A banner, "INFINITE MANA - BOTH PLAYERS", shows when it starts. Once agreed it
  stays on for that match, even if a switch is flipped.
- **Against a player without the mod, or with the switch off:** nothing changes, for either of
  you. Their game ignores the messages.
- The other fight cheats (Mana Regen, cooldown, HP, immunity, dash, Instant Powers) stay local.
- The Cheats panel has a line about this under the fight cheats.

## v25.1 Mana Regen

- **New cheat: Mana Regen** (Cheats panel, under Infinite Mana; off by default, local fights only).
  Your mana refills by itself, for ever. Spend some on a power and, half a second later, the bar
  starts coming back at the game's own charging speed: 30 a second, a full bar of 100 in about
  3.3 s. Holding charge still adds its own on top. Unlike Infinite Mana, the bar does go down when
  you use a power, then fills back up. With Infinite Mana on as well, the bar just stays full.
- Like the other fight cheats it is off online. It is timed with the game's delta time, so it
  refills just as fast on a phone running at 30 fps.

The Java side changed again (the new switch): rebuild `classes5.dex`.

## v25 Instant Powers, unlocks online, shorter impact frames

Requests from the comments on the impact-frame video:

- **New cheat: Instant Powers** (Cheats panel, off by default, local fights only). A power comes out
  within a couple of frames of the button, with no charge-up, and you can move and attack again
  right away while the power keeps going on its own.
  - **Stock characters and Creator characters:** the charge is cut to one frame, and so is the pose
    held after the throw. Projectiles and balls fly on their own. Moves that stay attached to the
    character (a rush, or a beam held in the hands) still play out in full, because those hitboxes
    vanish the moment the character stops attacking. Only the charge before the release is
    skipped; a multi-step power's later steps keep their timing.
  - **Jeff:** Meteor Shower's portals keep raining meteors without him. The Abyss Palm black hole
    goes off by itself when his punch would have landed. Solar Flare's wave and Corona's blast come
    out at once.
  - **Black Holing Scyther:** Event Horizon's black hole pulls on its own. The Void Lance rift
    fires its beam by itself once it has charged.
  - **Grey:** the Glitch Axe skips its wind-up and he is free right after the swing (about a quarter
    of a second instead of almost a second). Element Overload slams down, and the ice, the fire
    pillar and the spear rain carry on without him.
  - **Emerald Bot:** the RAIL CANNON fires at once and the beam stays where it was fired. The
    DRONE SWARM drones fly, shoot and set off the EMP while the bot moves.
  - Not changed: the zombies' powers (they are quick bites), and the cinematic specials.
- **Unlock switches work online:** Everything Unlocked, Infinite Money and Infinite XP now work in
  online and LAN play, like Chicken Characters already did. The game only reads them in menus, the
  shop and the save, never during a fight, so both phones still run the same fight.
- **Fight cheats stay off online** (Infinite Mana, No Skill Cooldown, Infinite HP & One-Tap KO,
  Absolute Immunity, Infinite Dash & Jump, Instant Powers). Online play is rollback netcode: each
  phone runs the whole fight from both players' button presses. A cheat that only one phone applies
  makes the two phones show different fights, and against a real player it would be cheating.
- **Impact frames:**
  - The camera no longer zooms in on the fighters. The picture shows the whole view, with a small
    shake, then fades out.
  - They are shorter: 0.27-0.37 s, or 0.53 s for a KO.
  - Their length is now measured in real time, using the game's own delta time. Before, it was
    counted in frames, so a phone running at 30 fps showed them twice as long (up to 1.5 s for a KO).
- **Cheats panel:** grouped into **Effects** (Blood, Impact Frames) at the top, **Fight cheats**
  (local fights) and **Unlocks** (online too). Saved settings carry over.

The Java side changed: build `classes5.dex` with `jeff/build/build_android.py` and pass it as
`classes5.dex=`.

## v24 Emerald Bot effects

A full effects pass on Emerald Bot:

- **Hits:** blows that land throw plasma sparks where they strike, more for heavier blows. When it is
  hit, sparks and armour chips fly off its plates.
- **Coolant instead of blood:** it bleeds glowing green coolant and black oil instead of red blood.
  The Blood switch still covers it.
- **Thrusters:** exhaust comes out of its back nozzle when it jumps, runs, dashes, dives or stomps,
  and while it is overdriven. Landings kick up dust, and so do its footsteps.
- **Marks on the floor:** Twin Hammer, Pulse Slam, Meteor Stomp, the grapple's slam, Thruster Dive and
  the OVERDRIVE burst leave glowing scorch marks and cracks that cool over a few seconds. ORBITAL
  JUDGMENT leaves a burning crater that throws embers and rock, then smokes.
- **Lightning:**
  - It crawls into the rail cannon's muzzle as it charges.
  - It bursts out of the EMP (and reaches the opponent) and out of the OVERDRIVE burst.
  - It crawls over its plates while it is overdriven.
- **RAIL CANNON:**
  - The screen flashes as it fires.
  - Sparks blow back out of the breech, and the far end throws sparks and debris.
  - Motes drift off the beam, and the barrel steams as it cools.
- **DRONE SWARM:** the drones leave exhaust trails.
- **Damage and KO:** under 30% HP it smokes and sparks. When it is knocked out it blows apart at the
  seams (sparks, chips, lightning, a flash), then lies smoking while its core flickers out.
- **Charging and victory:** when it charges energy, motes rise around it, rings pulse at its feet and
  lightning climbs to its core. The victory pose throws light rays from its core.
- **Screen flashes:** the biggest moments (the rail shot, the OVERDRIVE burst, the pillar's blow) flash
  the screen.

## v23 Emerald Bot Mk-III

More Emerald Bot, on top of everything in v22:

- **OVERDRIVE (double-tap shield; the CPU uses it once it is hurt):** it gathers itself and its core
  goes critical. A burst blows away anyone close. For the next ten seconds:
  - it glows: every strip has a hot twin with brighter plates, white-hot trim, lit thrusters and a
    shining rim;
  - it leaves afterimages and sheds embers;
  - it hits 30% harder and swings faster;
  - its skills get stronger: the RAIL CANNON fires a heavier beam that hits seven times, the DRONE
    SWARM sends four drones that fire twelve bolts, and the special becomes **ORBITAL JUDGMENT: FULL
    ARRAY**, with three satellites in the cutaway and three pillars closing in on the target.
  
  Then it vents steam ("COOLING...") and has to wait eight seconds before it can go again.
- **Running + A, Rocket Charge:** a shoulder tackle on full thrust. It hits three times and the last
  hit knocks down.
- **Running + B, Magnetic Grapple:** a clawed cable shoots out. If it catches someone, it reels them
  in, lifts them overhead and slams them into the floor. Guarding doesn't stop a grab.
- **Drone support fire:** its two drones now shoot on their own, now and then, at an opponent in
  reach (more often in OVERDRIVE).
- **Victory:** when every opponent is down it raises a fist to the sky while its drones circle above.

The Java side did not change: reuse the v21 `classes5.dex`.

## v22 Emerald Bot Mk-II "Jade Sentinel"

Emerald Bot is rebuilt from scratch: an emerald war-mech with its own code, art, effects and sounds.
Before, it ran on the zombies' code. Like the other added fighters, it is offline only.

- **Look:** a plated mech in pixel art, rendered from a posed rig. It has 27 animations: stand, walk,
  run, jump, fall, crouch, guard, three hurt poses, knockdown, charge, and every attack. Its chest core
  glows and pulses. It has a visor slit, thrusters, a forearm blade, and an arm that turns into a
  cannon. Two drones orbit its shoulders, and guarding raises a hex shield. It has a new face card.
- **Stats:** 3400 HP and 64 damage. It is a little slower on foot and faster in the air.
- **Attack A (plasma fists):** Plasma Jab → Piston Cross → Twin Hammer (both fists into the floor) →
  Rocket Uppercut (launches; the thrusters lift it).
- **Attack B (forearm blade):** Arc Blade → Reverse Arc (pops them up) → Saw Spin (three cuts) →
  Meteor Stomp (a thruster jump, then the fists come down with a shockwave that knocks down).
- **Down + A / B:** Plasma Jet (a short beam) / Pulse Slam (a ring of force that knocks down).
- **In the air, A / B:** Plasma Orb (a mortar shot that splashes on the floor) / Thruster Dive (a
  diving kick).
- **Skill 1, RAIL CANNON:** the arm becomes a cannon, charges, and fires a beam to the edge of the
  screen. It hits five times and the last hit knocks down. The recoil slides it back. If it is hit
  while charging, the shot is lost.
- **Skill 2, DRONE SWARM:** the two drones fly out, flank the opponent and fire three bolts each.
  Then they come home and the core lets off an EMP nova that blows the opponent away.
- **Special, ORBITAL JUDGMENT (Shield + Skill on a full bar; the CPU uses it too):** it locks on and
  holds the opponent. The view cuts to orbit, where its satellite charges over the planet's rim and
  fires. Back on the ground, a pillar of emerald light comes down from the sky. It burns eight times
  (unblockable), then the final blow (12× damage) sends the opponent flying. The bot can't be hurt
  while it calls the strike.
- Every blow lands on its animation's strike frame and steps in toward a close opponent. Full combos
  trigger the v21 impact frames.

The Java side did not change: reuse the v21 `classes5.dex`.

## v21 Impact frames, more blood, two new switches

- **Impact frames:** the blow that finishes a full combo freezes into a stylized picture of that
  moment, every time, in local fights. A combo is a run of hits on a reeling opponent (hurt, airborne
  or down, under 1.25 s apart). The finisher is the third or later hit that knocks down or launches,
  or a KO that ends a run of two or more. That matches how the game's own combos end: Erbito's chains
  go plain hit, plain hit, then a knockdown.
  - The game captures the actual frame and draws the attacker and the victim again on their own for
    their exact outlines. It then builds a white flash, a negative, and two alternating "ink" frames.
  - Each ink frame is a close-up on the impact with focus lines thrown the way the victim flies, a
    jagged burst in the attacker's hit colour, the victim lit white, and the attacker as a black
    silhouette with a rim light. A KO turns it red, with cracks.
  - Longer, heavier combos give a bigger burst and a longer hold. The hit count shows in the corner,
    plus "K.O." on a finishing blow. It ends by zooming back out into the fight.
  - Heavy-hit sounds play with it; a KO uses the game's own KO impact sound.
- **More blood:** denser sprays, more gobs, thicker and longer-lasting pools, and after a heavy hit
  the wound keeps pumping for a moment.
- **Cheats panel:** new **Blood** and **Impact Frames** switches. Both are on by default, and older
  saved settings keep them on. Like the rest of the mod's effects, they never run online.

The Java side (`classes5.dex`) changed: build it with `jeff/build/build_android.py` (needs
`android.jar`, `ecj.jar` and `r8.jar`) and pass it as `classes5.dex=`.

## v20.2 Online character select fixes

- **Grey shown four times online:** the character list lasts the whole session. A local character
  select added Jeff, Scyther, Grey, the zombies and Emerald Bot to it, and an online select opened
  afterwards still listed them. Online the game only knows Jeff, Scyther and Grey, so the zombies'
  and Emerald Bot's cards repeated Grey's. Now an online select takes all of the added fighters back
  out before it builds its cards. They return in the next local select.
- **Card art and MOD ONLY:** each select card stores the fighter's object in `charsel_char` and its
  roster ID in `charsel_id`. The v19.2 card code read `charsel_char`, so on a phone the custom cards
  never showed, and neither did v20.1's MOD ONLY badge. They read `charsel_id` now. The badge sits on
  the card's top edge, clear of the name.

## v20.1 Chickens online

- The **Chicken Characters** switch now works online, as in the plain Coco mod. When it is on, the
  chickens are in the online character select too. Every other cheat stays local-only.
- The Coco code reads this switch only to decide which fighters are listed and unlocked, never
  during a fight. A match between two phones with the Coco mod plays exactly as before.
- An opponent without the Coco mod can't load a chicken, and their game can crash. Online, the
  chickens' cards say **MOD ONLY** to make that clear. Pick a chicken only against players who
  have the mod.
- Jeff, Scyther, Grey, the zombies and Emerald Bot stay offline-only: only this build has them.

## v20 Blood and the enemy zombies' attacks

- Every hit that lands in a local fight now bleeds. Droplets spray away
  from the attacker, more and faster on heavier hits. They fall, splat into
  stains on the floor, then darken and fade. A fine mist hangs at the wound
  for a moment, and heavy blows add a few gobs. Pausing freezes the blood,
  and a new fight starts clean. Online matches draw none. The blood is
  purely visual: damage and the match are unchanged.
- The roster Zombie and Toxic Zombie now attack like the enemy zombies.
  - The strike plays at the enemy zombies' speed. Before, it played at a
    quarter speed and ended before the bite frame ever showed.
  - The bite lands on frame 2 with the enemy's hitbox: 21 px ahead,
    knockdown, launch and push, plus a small lunge.
  - Skill 1 is a lunging bite. Skill 2 is a savage bite.
- The Toxic Zombie trails the enemy's green dust. Every 15 steps it lets
  off the enemy's poison hit: a sixth of its damage with a short stun.
  The poison goes through the game's normal hit, so blocking and immunity
  work against it. Its savage bite releases the whole cloud at once.
- Both zombies groan now and then, and snarl as they strike, using the
  enemy zombies' sounds.
- Online guard: a running online match controller now counts as online,
  as well as the Online menu flag. Cheats, blood and the added fighters
  can never be active in an online match.

Rebuild over the shipped v19.5 APK:
`python jeff/build/rebuild_from_apk.py <v19.5.apk> <out> jeff/rebuild_metadata <keydir> classes5.dex=<classes5.dex from that APK>`.

## v19.5 Creator colors

- Imported combos, sub-combos, and skills use their selected slot colors
  for hits and projectiles in local fights.
- Effects 3 and 4 can apply the game's colored outline. The first
  available outline uses the shader. Additional outlines use tinted glows.
- Account backups include the second appearance layers, original move
  choices, and imported body and walking PNGs.

## v19.4 Creator fixes

- The Creator preview uses the same appearance drawing as local combat.
  It displays the second layers, imported bodies, and selected walking strip.
- Deleting a character also clears its saved move choices. A replacement
  made in that slot starts with the stock moves.
- The PNG picker recovers its pending document request when Android
  recreates the screen. Narrow sprite imports remain visible.
- Removing a fighter during a weapon cinematic restores damage and attack
  controls to its surviving controller.

## v19.3 Creator Update

- **Body PNG** and **Walk PNG** are in the Creator's scrolling appearance
  list after Body and Pose. Pick an image through Android's file picker.
  Use a transparent PNG for the body, or a horizontal PNG strip with
  2–12 square frames for the walk. The importer fits each cell to 64 × 64
  with its feet at the bottom. Files can be up to 8 MB and 512 pixels per
  frame. Each import applies to the open form. Use **Use default** to reset it.
- Hair, Face, Top, Mask, Hat, Over Top, Design, Overall, Back, Bottom and
  Feet each have a second row next to their original row. Each second row
  uses the same item strip and has its own color. Press **Save** to keep
  the second layers on the current form.
- Use **Shield + Skill** with a full mana bar and an opponent within
  range for weapon cinematics in offline fights. The eight non-bow
  styles use the equipped weapon's art. The bow uses Inferno Arrow.
- The six original-move selectors contain 69 textured choices. Scroll
  the item strip past the stock choices. Saving binds each selection to
  the edited form, including the first custom character.
- Emerald Bot replaces Cosmic Frog in the offline roster. Select it as
  a CPU opponent in Training or play it yourself. (v22 rebuilt it as the
  Mk-II; see the top of this file.)

### Rebuild v19.3 from the signed v18.1 APK

Use the same signing certificate as your installed copy. The Android
tools directory must contain `android.jar`, `ecj.jar`, and `r8.jar`.

```sh
python jeff/build/build_android.py <android-tools> <java-output>
python jeff/build/rebuild_from_apk.py <v18.1.apk> <output> jeff/rebuild_metadata <keydir> \
  classes5.dex=<java-output>/dex/classes.dex
```


Jeff is drawn from the original artwork (`art/jeff_reference.jpg`): the drawing is cut into its
parts (head + ears + snout, eyes, body, bandana, tail, arms, feet) and re-posed for every frame as
64-px-scale pixel art with 1 px outlines, i.e. the same size/look as the game's fighters
(benchmark: Erbito Black Rose, `o_plr_erbitobkr`).

## Moves

| Input | Move |
|---|---|
| Attack A | **Dark flame punches**: jab -> cross -> hook -> flame flurry (5 quick hits) -> uppercut (launches, knocks down) |
| Attack B | **Blue flame kicks**: front kick -> roundhouse -> spinning back kick -> axe kick (heel slams down, knockdown) |
| Down + attack A / B | crouching jab / flame sweep (trips) |
| Air attack A / B | air punch / diving flame kick |
| Shield | crouches and **blocks with both hands** |
| Skill | **Meteor Shower**: three black holes tear open in the sky and rain meteors wrapped in dark blue flame onto the ground in front of him |
| Down + skill | **Abyss Palm**: his palm opens a black hole that drags the opponent in, then his punch detonates it |
| **Shield + skill together** (full energy bar) | **Bone Breaker**: Jeff dashes and grabs the nearest enemy, X-ray cutscene (arm CRACK, ribs SNAP, spine CRUNCH, skull CRACK, K.O.), the opponent's HP is set to **0** |
| **Double-tap shield** | **Switch power**: blue (dark flame) <-> red (the sun). Blue fire spins up round him and turns to sun fire, and he turns black from the feet up: the red-power form (see below). Double-tap again to go back. |
| **Double-tap skill** (full bar) | **RED BLACK HOLE** cinematic: a black hole ringed in sun fire opens over the opponent, pulls them up, stretches them thin and swallows them, then bursts. **K.O.** (HP set to 0) |
| **Double-tap shield + double-tap skill together** (full bar) | **HOLLOW PURPLE** cinematic: blue in one hand, red in the other, he merges them into a purple orb, flicks it, a purple nuclear blast, then he strikes a pose. **K.O.** |

In the **red power** he fights with a **sun sword** (front hand) and a **sun shield** (back hand):

| Input (red power) | Move |
|---|---|
| Attack A | **Sun sword**: slash -> rising slash -> thrust -> spin slash -> solar cleave (knockdown) |
| Attack B | **Sun shield**: shield bash -> shield uppercut (launches) -> shield charge -> sun slam (knockdown, shock ring) |
| Down / air attacks | the same blows as blue, burning with sun fire |
| Shield | raises the sun shield |
| Skill | **Solar Flare**: a crescent of sun fire flies across the screen (5 hits) |
| Down + skill | **Corona**: the sun on his shield flares and blasts both sides, with shock rings |

With a full bar, one skill tap waits about a quarter of a second (16 frames) to see if a second
tap follows. One tap then gives the normal skill (down is remembered, so down + skill still gives
skill 2), or the Bone Breaker if shield was held. A double tap gives a cinematic. Both cinematics
make Jeff untouchable while they play. The K.O. lands as the fight fades back in, the same way as
the Bone Breaker.

**The red-power form** is the user's "dark Jeff" drawing: the same body gone black, glowing white
eyes with a flat top, ringed in yellow, and a white chest tag with two black buttons. Every body
animation has a black copy (`jeff_d_*.png`, rendered by `rig.py` in its `dark` style). The game's
logic always sees the normal sprite. Only the draw swaps in the black copy, so every state
(hurt, knocked down, jumping...) has the right form without touching the framework. The eyes also
get a soft additive glow, and the HUD portrait switches to a black-form card (`jeff_face_d.png`).
The transformation draws the new form row by row from his feet up, with a band of fire at the edge.

The flame is blue fire with darkness flowing inside it, in pixel art (`art/flame.py`: a 5-colour
palette from black-indigo to white-cyan, ordered dithering, hard edges, a dark rim). The game draws
it on whichever fist or foot is burning in the current frame; `art/anims.py` records those points
per frame. The black holes and meteors use the same pixel style. Jeff himself keeps the original
look from the drawing.

Stats (edit in `src/jeff.c`, `gml_Object_o_jeff_Create_0`): HP 2300, damage 46, walk 3.2, run 7.4,
skill costs 55 / 45 (same in both powers). The three finishers (Bone Breaker, Red Black Hole, Hollow
Purple) each need a full energy bar and cost all of it.

## How it is wired into the game

The game is a GameMaker **YYC** build: all game logic is native code in `libyoyo.so`; the Coco mod
added its fighters as an extra code segment + objects appended to `game.droid`. Jeff uses the same
technique, chained on top of the mod:

* `src/hooks.c`
  * `jeff_initllvm` — runs after the mod's `InitLLVM` hook and appends Jeff's 8 event functions to
    the YYC function table (code ids `0xe65..0xe6c`).
  * `jeff_get_char` — `scr_menu_get_char(1005)` returns Jeff (name, title, object 685, face card…);
    every other id falls through to the mod's hook.
  * `jeff_charsel_ext` — after the mod rebuilds `global.charord`, Jeff (id 1005) is put first in the
    character select list and marked owned (`global.char[1005] = 1`). Only outside online/LAN mode
    (`global.game_gm != 2`): in online character select Jeff is left out, and a Jeff pick left over
    from an offline match is cleared (`game_plrchar[1..2] = -1`), because the other player's game
    has no `o_jeff`.
* `src/jeff.c` — the fighter. Same structure as the game's own characters: `scr_plr_step` does
  movement/inputs, `alarm[3]`/`alarm[2]` drive the combo chain (native copies of the game's
  `scr_combos_*` / `scr_alarm2_combo`), melee hits use the game's `scr_combo_normal`, projectiles
  spawn `o_mask_hit` hitboxes, so blocking, knockback and KO work like for everyone else.
* `build/elfpatch.py` — adds two PT_LOAD segments (code @ `0x3600000`, data/bss @ `0x3700000`),
  relocates the program header table and patches 5 branches plus 2 instructions (the cheat
  setter and the per-frame `RunnerJNILib.Process` entry), each verified first.
* `build/dexpatch.py` — the user's save-recovery fix in the Coco mod's Java code (`classes5.dex`,
  `com.coco.transfer.SaveStore.recover`). It removes the half-written tree instead of throwing
  "The save recovery copy is missing.". It is 15 bytes patched in place, with the DEX checksum and
  signature recomputed.
* `build/droidpatch.py` — adds object `o_jeff` (#685, parent `o_parent_character`) to `game.droid`.
  It also carries the user's shader fix: the game's screen-distortion shader divided by
  `dot(B,B)`, which is 0 at the centre of the effect, and now clamps it to at least 0.01 (same
  length, patched in place).
* `art/` — everything is generated: `anims.py` (body in both forms, including the kicking legs
  from `rig.py`, and the sun sword's angle per frame), `flame.py` (the dark flame, meteors and
  black holes, in blue / sun / purple palettes), `sun.py` (sun sword and shield, Solar Flare,
  transformation swirl, and the art of both cinematics: red black hole, blue/red/purple orbs,
  nuclear blast, shock ring, skies), `vfx.py` + `cutscene.py` (Bone Breaker), `face.py` (portrait
  card using the game's card frame), `sfx.py` (bone cracks, KO, flame, meteor, black hole, power
  switch, nuclear blast). Other sounds are the game's own.

## Build

```
pip install numpy pillow scipy            # art
# + clang/ld.lld, binutils nm, llvm-objdump, ffmpeg (libvorbis), java + uber-apk-signer.jar
python build/build.py --parts WOTU_COCO69.apk.xz.part0{1..5} --out out --signer uber-apk-signer.jar
# --assets out/assets reuses already rendered art (the art takes a few minutes)
```

Output: `out/WOTU_COCO69_Jeff.apk`, signed with the debug key built into uber-apk-signer. That is
the same certificate the Coco build is signed with
(SHA-256 `1E:08:A9:03:AE:F9:C3:A7:21:51:0B:64:EC:76:4D:01:D3:D0:94:EB:95:41:61:B6:25:44:EA:8F:18:7B:59:53`),
and the package name and version (`com.GamerMind.Warriors_of_the_Universe_CocoV3`, 2.8.1 / 2008041)
are unchanged. After signing, `build.py` compares the certificate with the input APK's and stops if
they differ. To compare any two APKs: `python build/apksig.py old.apk new.apk`.

`tests/emu_test.py` runs the injected code under Unicorn with a mocked engine (table registration,
menu + select hooks incl. the online select gating, create, both combos, both skills, the special,
the power switch both ways, the red combos and skills, both cinematics and their K.O., the tap
timing, the CPU's finishers, destroy):

```
pip install unicorn
python tests/emu_test.py out/libyoyo.so out/gen/jeff.elf out/gen/engine.ld
```

## Notes

* Same certificate, package and version as the Coco build, so it installs **as an update** over an
  existing Coco install, with no uninstall, and the app's data is kept. Because the version code is
  unchanged, the original Coco APK can also be installed back over it the same way.
* Built and checked statically + in emulation only; it has not been run on a phone yet. Try the
  update on one phone with a test account before sending it out.
* Jeff, Scyther and Grey are offline only. None of them appears in online/LAN character select:
  other players' games don't have them, and the instant-KO finishers aren't fair against real players.
  Online play itself is not changed.
* **Cheats work in local fights only.** The Coco build's Cheats menu (Infinite Mana, No Skill
  Cooldown, Chicken Characters, Infinite Money, Everything Unlocked, Infinite XP, Infinite HP &
  One-Tap KO, Absolute Immunity, Infinite Dash & Jump) keeps its switches, but in online / LAN play
  (`global.game_gm == 2`) all of them are off except Chicken Characters (see v20.1), and the pause
  menu has no Cheats button there.
  Back in a local mode, the switches apply again, including ones flipped in the meantime. How:
  the mod keeps the switches in one word (`0x3060000`, bits 0..8) written only by the JNI method
  `nativeSetCheats`; that method now branches to `jeff_cheats_set`, which stores the player's
  choice, and `RunnerJNILib.Process` (once a frame, before the game runs) goes through
  `jeff_process_hook`, which sets the word to the Chicken bit alone online and to the choice
  otherwise (`src/hooks.c`).
  The patched sites are checked instruction by instruction before patching (`build/elfpatch.py`).

## Black Holing Scyther (char id 1006, object 686)

A cosmic-violet fighting rooster with a double-bladed obsidian scythe. Art is generated by
`art/scyther/` (rig, weapon, rifts, 3D arcs, VFX, cutscene, void stage, face, sfx) at 2x pixel
density and drawn at half scale; code is `src/scyther.c`.

| Input | Move |
|---|---|
| Attack A | Rift Cleave -> Twin Crescent -> **Comet Thrust** -> Orbit Reap -> Event Horizon Cleave |
| Attack B | Crescent Throw -> Spur Vault -> **Phase Step** (blinks through the opponent 3x) -> Dimensional Stitch -> Singular Rend (portal, cuts from behind) |
| Run + attack | **Meteor Dash** - dashes straight through the opponent, leaves a tear behind, then the rest of the combo |
| Down + attack A / B | Ground Reaper (trip) / **Rising Moon** (launcher) |
| Air attack A / B | Falling Star, attack again -> **Sky Splitter** (diving cleave, crater) / **Gravity Drop** (plunge, crater) |
| Skill | Event Horizon - a black hole that drags the opponent in, then collapses |
| Down + skill | Void Lance - an aperture tear fires a beam, ends in a nova |
| Shield + skill (full bar) | SINGULARITY - cutscene, one huge unblockable hit (no instant K.O.), then the stage becomes a void of floating rocks |

Pacing: moves are 16-46 frames at 60 fps, each one moves him (lunges, hops, dashes, blinks, dives)
and homes in on the opponent so the cut connects; he stops at contact instead of walking through
(except Meteor Dash, which is meant to pass through).

3D, drawn by the game every frame from the scythe's real pose: blade trails (triangle strips from
mid-blade to tip across the last 10 poses, split in front of / behind the body), shockwave rings in
a perspective ground plane (far half behind him, near half in front), debris thrown with depth
(scaled and sorted by z), portals that turn edge-on -> facing -> edge-on, motion smears along his
velocity. Pre-rendered 3D: the swing arcs and the scythe sprite (angle, tilted orbit, spinning disc).

The void stage: the stages paint their scenery with background/tile layers and with placed
instances (`o_map_bk` paints the whole backdrop from a 900000-deep instance layer; `o_tile_*` are
trees, houses, grass). Everything behind the fighters is hidden: layers with `layer_set_visible`,
scenery instances (listed from game.droid at build time by `build/gen_stage.py`) with
`visible = false`, so they keep their collisions. Draw Begin then paints space, floating rocks and a
perspective stone slab on every solid platform (the top face narrows toward the camera centre, so it
parallaxes as the camera pans). If a device never runs Draw Begin, the normal Draw event paints it.

In the cutscene's last act the rooster is drawn live from his 2x sprites, so he stays sharp on any
screen size. Offline only, same as Jeff.

## Grey (char id 1007, object 687)

A dark grey stickman: glitch, clones and every element. He is not drawn from sprite frames. Each
frame, `src/grey.c` draws his lines from a skeleton: every bone is a white square stretched and
rotated, with round caps, an outline pass and a darker far side. Every attack is an eased
keyframe timeline with timed events, authored in `art/grey/moves.py` and exported to
`gen/grey_moves.h`. That makes all his motion smooth at 60 fps, and going from any pose to any
other (attacks, walking, landing, getting hit) cross-fades. Walking and running are procedural,
paced by how far he actually moves, so his feet don't slide. He front-flips at the top of a jump.
Fast moves leave cyan / magenta afterimages, and he glitches (an RGB split plus jitter) on
teleports, clones and now and then while idle.

| Input | Move |
|---|---|
| Attack A | Glitch Jab-Cross -> **Clone Cut** (a glitch sword appears mid-swing while a clone slashes from behind the opponent) -> **Frost Rise** (ice spikes in a row, rising uppercut) -> **Fireball Flip** (a backflip, two fireballs thrown upside down) -> **Fatal Glitch** (teleports behind, three clones and Grey run him through with glitch spears at once, shatter, knockdown) |
| Attack B | Roundhouse -> **Twin Clone Kick** (low sweep while a clone flies over with a kick) -> **Ice Lance Shatter** (a lance erupts under the opponent, a spinning heel shatters it into shards) -> **Meteor Axe** (jump, front flip, burning heel, knockdown) |
| Down + attack A / B | Glitch Sweep Blade (trips) / Frost Slide |
| Air attack A (keep pressing) | Aerial Glitch Spin -> **Clone Uplink** (a rising knee while a clone appears under the opponent and launches him with a lightning uppercut) -> **Data Crash** (a front flip, then straight down with the glitch spear; the floor quakes: shock rings, ice spikes, a scorch mark, knockdown). The chain only goes on while he is still in the air |
| Air attack B | Phantom Dive (dive kick with a clone echo) |
| Run + attack | Glitch Dash: through the opponent, three echoes slash behind him |
| Skill | **Glitch Axe**: a two-handed glitch axe materialises in his hands; he coils low with it trailing behind, then swings it up from the floor (sparks as it scrapes) through the opponent and overhead, launching them high into the air (they fly and fall). The axe glitches away as he settles |
| Down + skill | **Element Overload**: ice prison, fire pillar, glitch spear rain |
| **Double-tap shield** | **Bow stance** on / off: a glitch bow forms in his hand out of fire and pixels (or breaks up into pixels). He keeps it while he moves and guards; his attacks are unchanged. |
| Shield + skill in the bow stance (full bar) | **INFERNO ARROW** (380 frames, 6.3 s): fire spirals into his bow hand as he nocks an arrow and takes a first pull on the string, then a close-up: a giant bow of fire forms in his hand, embers peeling off it. His fingers hook the string and he draws it back in two heavy heaves, elbow rising behind him, the arrow sliding back through the bow and the limbs bending, until his hand anchors at his jaw; he holds, the bow arm trembling, while the flame at the arrowhead swells at the grip. Release: his fingers flick open, the string snaps forward and the limbs spring back, a burst at the nock, and the camera whips after the arrow; it streaks low over a dusty plain through white speed rings, tearing the ground up into dust. It strikes: an orange flash over a dark red dome, then a yellow card with ink focus lines. From straight above the crater rips open (molten cracks, a ragged dust shock ring, rocks blasted up at the camera). White-out: a black spike of earth thrown up. A cel-shaded mushroom cloud rises over the plain, rocks flying on arcs, a shock ring racing along the ground. Back down to the fight: one huge unblockable blow (launch + knockdown), and the cloud still stands behind the opponent. Not an instant K.O. The CPU picks either ultimate. |
| Shield + skill (full bar) | **MOONFALL** (500 frames, 8.3 s at 60 fps): Grey reaches up and the sky tears open (glitch lightning, the picture jolting); the Moon glitches into it, huge, and the ground convulses with the tides it raises. The camera climbs through the cloud deck and out of the atmosphere (the horizon, the thin blue limb, the stars) and pulls back to the whole system: Earth and Moon at their real size ratio, the Moon darker than the Earth as in every photo of the two. Teleported inside the Roche limit, the Moon falls freely on a real Kepler orbit (it swings in from the side and strikes at 38 degrees, the likeliest angle), stretched toward the Earth by tides, cracking and shedding a stream of debris; in the last moments whole chunks break off its Earth-facing side and strike first. Contact in slow motion: a jetting flash, a plume of rock vapour rising and cooling from white-hot to smoke, the Moon ploughing in and flattening, the camera holding on it as a crust wave sweeps the whole globe (its shock front following the ragged edge of the melt) and leaves a magma ocean behind it, the air over the melted limb glowing orange, molten ejecta on ballistic arcs under inverse-square gravity (the fastest escape), splashes where they fall back, and a debris disc spreading round the planet with Kepler shear. White-out, back down: the battlefield is now a lava world for the rest of the match (a burning sky with the debris ring arcing over it, volcanoes with lava rivers, cooled basalt with glowing cracks underfoot, embers, ash, volcanic lightning), and one huge unblockable blow lands. Not an instant K.O. |

The framework's `sprite_index` values for Grey are tiny invisible marker strips, one per state
(stand, walk, run, jump, fall, crouch, defend, charge, hurt, knocked down), so the game's own logic
sees normal sprites. Grey reads them to pick his pose. Effects are pixel art from
`art/grey/fx.py` (fire reuses Jeff's flame renderer with the sun palette). Grey loads his four
sounds (glitch, clone, ice, crash) into memory and plays at most two of them at once.
Offline only, like Jeff and Scyther. Stats: HP 2200, damage 47, walk 3.6, run 8.4, skill costs 55 / 50.

**Effects layer** (all in `src/grey.c`, drawn every frame in this order):
* ground marks: scorch under fire explosions, frost under ice, both fade out over a few seconds;
* afterimages, then **ribbon trails**: triangle strips following his hands, feet and the blade
  tip over the last 9 frames, white at the head, cyan then magenta at the tail, only on the
  points that are actually moving fast (so idle stays clean, and a teleport never smears across
  the screen);
* clones as **holograms**: a cyan glow, a slight flicker, scanlines running down them, and they
  scatter into pixels and bits when they fade;
* a **neon glow** round Grey himself (brighter while charging and attacking, strongest in the
  special), then the stickman, then glitch tear bars across him while he glitches;
* projectiles with a glow, embers and smoke behind fireballs, frost behind ice, pixels behind
  spears;
* **lightning**: jagged two-pass strips (coloured glow, white core) re-rolled every other frame;
* a 200-slot **particle system**: sparks, embers, frost, falling pixels, smoke, speed lines,
  0/1 bits, ice chips, flashes;
* every blow that lands: an impact star, a flash, sparks, speed lines bursting out and the
  element's own debris. Grey's own blows **hit-stop** him for a few frames (6 on a knockdown,
  3 on a heavy hit) and knockdowns tear the screen for a moment. All of this only when the
  hitbox actually overlaps an opponent: a whiff stays clean and never freezes;
* air dashes have their own pose: he blinks (glitch burst) and streaks, leaving afterimages and
  pixels; breaking into a run kicks off with a glitch, and getting up from a knockdown he
  **reboots** (pixels rush back into him);
* charging: data pours up off him and rains down round him, with rings pulsing at his feet;
* at rest, now and then (every ~7 s) a glitch sword materialises in his hand, he spins it and
  dismisses it; once **every opponent is down** he does his **victory**: twirls the blade, a
  hologram clone appears back to back with him, the blade shatters and he holds the pose (until
  a new round starts or he moves). Neither has hitboxes;
* he **materialises** out of rushing pixels when the match starts, **glitches** and sheds pixels
  when he is hit, crashes in a burst of pixels, bits and dust when knocked down, and on a **K.O.**
  he is deleted pixel by pixel down to a faint ghost (back to normal if the round restarts);
* landing dust and a ring, take-off puffs, speed lines while running, data pouring off him while
  he charges, a stray bit now and then at idle.

Each frame's primitive vertices are budgeted (1400) and every strip is checked for finite
coordinates before it is drawn.

The HUD / select portrait shows him in a rising slash with the glitch blade, his hologram clone
back to back with him, on a glitching screen (cyan back-glow, data rain, rim light, torn rows).
The select-screen preview has a soft cyan glow and a glitch flicker.

## Crash in Event Horizon Cleave

Reported from play twice, in two different matches: Scyther vs Scyther on the void stage, and
Scyther vs Jeff on the training stage. Frame by frame, both screen recordings stop at the same
instant. The giant tear is open, Scyther is in the cleave's recovery pose, and the screen then
freezes and the app closes. That is the move's second event, about 2/3 s in, "the tear snaps
shut". It spawned a second knockdown hit, a burst, a harder camera shake (4) and started a
streamed sound at a raised pitch. Under the emulator none of this ever faulted. The game's code
for audio, hits and the camera can't be stepped through here, so the exact failing call isn't
known.

What changed:

* Event Horizon Cleave no longer has that second event. The slam is now the knockdown, with the
  damage of both old hits combined. The tear seals with its own animation and nothing fires as it
  closes. A test checks this: one hit, on the slam, and nothing after it.
* Our streamed sounds (both fighters): the pitch is only set on a sound that really started (a
  failed start returns -1, which the old code passed on). At most 3 of Scyther's streams play at
  once, and at most one new one starts per frame.
* Earlier hardening stays: no stream plays twice at once, triangle strips are checked, the angle
  and sine helpers are bounded, and Create starts from a clean state.

This is not confirmed on a phone yet.

### v16: the streams' pitch (Event Horizon Cleave again, and Grey's Fatal Glitch)

Two more screen recordings (v15): Scyther's Event Horizon Cleave froze and closed again, about 20
frames after the slam, with the second event already gone; and Grey froze and closed on the first
frames of Fatal Glitch (combo A's last hit). Every freeze, in both videos and in the earlier reports,
came where one of our streamed sounds was playing slowed down: the cleave plays its slash and rip
streams at pitch 0.8 (with the Orbit Reap spin at 0.95 still going), Fatal Glitch starts the glitch
stream at 0.9. The same streams at pitch 1 or above played in the same matches without trouble
(Clone Cut's glitch at 1.2, Frost Rise's ice at 1.0). A stream decodes on its own thread, and a slowed
voice makes the game's audio pull its samples differently, so:

* our streamed sounds (all three fighters) now always play at their own pitch; only the game's own
  sounds, which are in memory, are pitched. A test checks it: 193 streams in the full run, none
  pitched (the v15 build fails it).
* at most 2 of a fighter's streams play at once (Scyther had 3 going when it froze), and Jeff, like the
  others, starts at most one new stream per frame.

### v17 buffered effects

Event Horizon Cleave and Fatal Glitch use the original sound effects decoded
into memory. All 21 custom effects for Jeff, Scyther and Grey use the same
loader. It checks each buffer before registering it and plays a stock game
sound if the clip fails to load. ARM64 tests exercise both finishers, verify
that the buffers stay alive and simulate missing or malformed audio. Android
device playback still needs verification.

### v19.2 character cards, Creator moves, and Cosmic Frog

- Ten added fighters have 48 × 77 roster cards. Each card keeps its own
  portrait and fits its name inside the footer.
- The Creator's six existing tabs now have 69 additional cards based on
  original moves from 14 fighters. Use the arrow to scroll past the stock
  options. Each of the two Combo, Sub Combo, and Skill slots accepts the
  cards for its category. The old button over the Name field is gone.
- Move selections save per form when you press Save. The original two
  combo presets migrate automatically when that form is loaded.
- Zombie, Toxic Zombie, and Cosmic Frog initialize the voice fields used
  by ordinary hits. Training dummies keep the damage they take, and the
  Infinite HP setting only protects the player.
- Cosmic Frog has 5,400 HP, 112 base damage, faster movement, new stances,
  and separate comet tongue and nova animations and attacks.

Rebuild using the matching signed v18.1 APK, the bundled metadata, and a
Pillow installation. `jeff/build/rebuild_from_apk.py` builds the cards
directly from the supplied APK's portraits and fighter textures.

### v19.1 Training fixes

- Cosmic Frog and Toxic Zombie use the correct fighter, portrait and sprites
  when the runner returns a typed object ID.
- The added fighters always use the stock movement and input step. The poison
  aura follows the match controller's end-of-match state and the global pause.
- Creator walking and combo sprites, No Knockback, and Training dummy health
  accept the runner's typed IDs.

The APK uses the same package and signing certificate as v19. To rebuild it,
run `python jeff/build/rebuild_from_apk.py <v19.apk> <out> jeff/rebuild_metadata <keydir>`.

### v19 offline Creator and roster

- Added Zombie, Toxic Zombie and Cosmic Frog to offline character select.
- Effects 3 and 4 save independent palette picks. Their particles use the
  chosen tint, with a tinted glow for effects that would use a screen shader.
- Bot damage uses the active controller. In Training, a CPU with overflowing
  health uses its battle base HP, or 100,000 HP when the base also overflows.
- Custom walking uses the layered character sprites with a cadence that follows
  the saved Pose and the distance walked.
- In the Creator, tap **Combo preset** below the preview while editing Combo A
  or Combo B to cycle Standard, Arashi and Erbito for that slot.
- **Guard + Down + Punch** cycles Grave Claw and Toxic Flask during a local
  match. **Guard + Punch** uses the equipped item.
- **Guard + tap Down** breaks a combo while hurt with a full break meter and
  surrounds the fighter with a short damaging aura.
- **Guard + Down + Kick** toggles No Knockback for the current app session.
  Infinite Mana and Infinite Dash & Jump are available in **Cheats** offline.

Rebuild this release over the v18.1 APK using
`python jeff/build/rebuild_from_apk.py <v18.1.apk> <out> jeff/rebuild_metadata <keydir>`.
Use the matching debug signer and the toolchain described above. The source
archive includes the sprite metadata required for that rebuild.

### v18.1 teleport collision check

The v17 clips reach Phase Step after Spur Vault and the opening glitch
frames of Fatal Glitch. Both moves now read the active room width and validate
the fighter's collision bounds before checking the translated hitbox in world
coordinates. A solid obstacle, a room edge or invalid bounds blocks the blink
before the fighter moves or turns.

## CPU opponents

Reported from play: when Jeff was the CPU, his attacks didn't hurt the player. The game's AI
(`scr_ai_medium`) presses attack from up to ~50 px away (plus a lead for the target's speed) and
never holds shield and skill together. The likely cause is that the CPU's short punches fell short,
and it could never use a shield + skill special. This is not confirmed on a phone. Both characters
now:

* step in a little at the start of each melee move, only toward an opponent close in front (Jeff:
  within 90 px, at most 40 px over 6 frames; Scyther: within its reach + 60 px, at most 45 px).
  They turn round only when the opponent is right behind. (An earlier version lunged from up to
  ~170 px away, which looked like a random dash at the start of an attack; reported from play and
  toned down.)
* use their special when the CPU (`plr_controller == 2`) presses skill with a full bar and an
  opponent in reach. CPU Jeff picks one of his three finishers at random. The CPU may also
  double-tap shield and switch his power, then not again for 600 frames.

The emulator test covers both, for Scyther and for Jeff. It has not been checked on a phone yet.
