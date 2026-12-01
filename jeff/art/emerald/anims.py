"""Emerald Bot Mk-II's animations: keyframed poses for mech.py (name -> frames, keys, loop)."""

N = dict(torso=6, head=-4, fu=25, fe=75, bu=-10, be=85, ft=16, fk=26, bt=-14, bk=18)   # fighting stance


def P(*bases, **kw):
    d = dict(N)
    for b in bases: d.update(b)
    d.update(kw)
    return d


CROUCH = dict(torso=14, ft=58, fk=110, bt=-6, bk=104, fu=35, fe=85, bu=10, be=90)
AIR = dict(ground=0, hy=-30, ft=38, fk=64, bt=6, bk=52)
CLEGS = {k: v for k, v in CROUCH.items() if k in ('ft', 'fk', 'bt', 'bk')}

ANIMS = {
    # --- states ----------------------------------------------------------------------------------
    'stand': (8, [(0, P(core=0.8)), (0.5, P(torso=8, fu=28, fe=70, bu=-7, core=1.35, head=-2)), (1, P(core=0.8))], True),
    'walk': (8, [(0, P(ft=26, fk=8, bt=-22, bk=30, fu=12, bu=4)),
                 (0.25, P(ft=4, fk=40, bt=2, bk=6, fu=22, bu=-8)),
                 (0.5, P(ft=-20, fk=26, bt=24, bk=10, fu=34, bu=-22)),
                 (0.75, P(ft=2, fk=6, bt=4, bk=40, fu=22, bu=-8)),
                 (1, P(ft=26, fk=8, bt=-22, bk=30, fu=12, bu=4))], True),
    'run': (6, [(0, P(torso=24, head=-14, ft=46, fk=40, bt=-34, bk=56, fu=-30, fe=60, bu=40, be=70, thrust=0.7)),
                (0.5, P(torso=26, head=-16, ft=-26, fk=70, bt=44, bk=30, fu=40, fe=70, bu=-30, be=60, thrust=1.0)),
                (1, P(torso=24, head=-14, ft=46, fk=40, bt=-34, bk=56, fu=-30, fe=60, bu=40, be=70, thrust=0.7))], True),
    'jump': (2, [(0, P(AIR, thrust=1.0, fu=-30, fe=40, bu=-50, be=40, torso=2)),
                 (1, P(AIR, thrust=0.6, fu=-20, fe=50, bu=-40, be=50, torso=4))], False),
    'fall': (2, [(0, P(ground=0, hy=-30, ft=20, fk=20, bt=-10, bk=24, fu=60, fe=50, bu=40, be=60, thrust=0.3)),
                 (1, P(ground=0, hy=-30, ft=16, fk=14, bt=-8, bk=18, fu=70, fe=40, bu=50, be=50, thrust=0.0))], False),
    'crouch': (2, [(0, P(CROUCH)), (1, P(CROUCH, core=1.2))], False),
    'guard': (2, [(0, P(fu=70, fe=110, bu=60, be=112, torso=2, eye=1.6)), (1, P(fu=72, fe=108, bu=62, be=110, torso=3, eye=1.6, core=1.2))], False),
    'hurt': (2, [(0, P(torso=-18, head=-20, fu=-30, fe=30, bu=-50, be=20, hurt=1, eye=0.6)),
                 (1, P(torso=-12, head=-12, fu=-10, fe=50, bu=-30, be=40, eye=0.8))], False),
    'hurtup': (1, [(0, P(ground=0, hy=-30, torso=-34, head=-20, fu=-60, fe=20, bu=-80, be=20, ft=40, fk=40, bt=30, bk=50, eye=0.6))], False),
    'hurtdown': (1, [(0, P(ground=0, hy=-26, torso=-60, head=-10, fu=-100, fe=10, bu=-110, be=10, ft=70, fk=20, bt=60, bk=30, eye=0.6))], False),
    'fallen': (2, [(0, P(ground=0, hx=8, hy=-6, torso=-86, head=-6, ft=86, fk=4, bt=80, bk=10, ff=-88, bf=-84,
                         fu=-96, fe=8, bu=-84, be=18, eye=0.4, core=0.5)),
                   (1, P(ground=0, hx=8, hy=-6, torso=-86, head=-8, ft=86, fk=4, bt=80, bk=10, ff=-88, bf=-84,
                         fu=-96, fe=8, bu=-84, be=18, eye=0.6, core=0.7))], False),
    'charge': (4, [(0, P(CROUCH, fu=-25, fe=25, bu=-35, be=25, core=1.0, eye=1.5, thrust=0.4)),
                   (0.5, P(CROUCH, fu=-30, fe=20, bu=-40, be=20, core=1.6, eye=2.0, thrust=0.8)),
                   (1, P(CROUCH, fu=-25, fe=25, bu=-35, be=25, core=1.0, eye=1.5, thrust=0.4))], True),
    # --- attack A: plasma fists ----------------------------------------------------------------------
    'a1': (5, [(0, P()), (0.3, P(fu=8, fe=115, torso=2)), (0.5, P(fu=84, fe=4, torso=12, ft=26, bt=-22, eye=1.4)),
               (0.8, P(fu=82, fe=8, torso=12, ft=26, bt=-22)), (1, P())], False),
    'a2': (5, [(0, P()), (0.3, P(bu=-30, be=100, torso=0, fu=40, fe=90)),
               (0.5, P(bu=84, be=2, torso=20, fu=-12, fe=105, ft=30, bt=-26, eye=1.4)),
               (0.8, P(bu=82, be=6, torso=20, fu=-10, fe=100, ft=30, bt=-26)), (1, P())], False),
    'a3': (6, [(0, P()), (0.35, P(fu=170, fe=12, bu=165, be=20, torso=-8, head=-12)),
               (0.6, P(CLEGS, fu=62, fe=28, bu=58, be=34, torso=26, head=8, eye=1.6)),
               (0.85, P(CLEGS, fu=58, fe=30, bu=54, be=36, torso=28)), (1, P())], False),
    'a4': (8, [(0, P(CROUCH)), (0.2, P(CROUCH, fu=15, fe=125, torso=22)),
               (0.45, P(ground=0, hy=-34, fu=168, fe=12, bu=-40, be=60, torso=-12, head=-14, ft=30, fk=50, bt=-20, bk=40, thrust=1.0, eye=2.0, core=1.5)),
               (0.75, P(ground=0, hy=-38, fu=172, fe=8, bu=-30, be=60, torso=-14, head=-16, ft=20, fk=40, bt=-10, bk=30, thrust=0.7)),
               (1, P(ground=0, hy=-32, fu=120, fe=30, torso=-4, ft=20, fk=30, bt=-10, bk=30, thrust=0.2))], False),
    # --- attack B: energy blade ----------------------------------------------------------------------
    'b1': (6, [(0, P()), (0.3, P(fu=155, fe=0, blade=1, torso=0, head=-10)),
               (0.55, P(fu=40, fe=0, blade=1, torso=18, ft=30, bt=-24, eye=1.4)), (0.8, P(fu=20, fe=10, blade=1, torso=20, ft=30, bt=-24)),
               (1, P(blade=0.4))], False),
    'b2': (6, [(0, P(blade=0.4)), (0.3, P(fu=-10, fe=30, blade=1, torso=16)),
               (0.55, P(fu=160, fe=0, blade=1, torso=-6, head=-14, eye=1.4)), (0.8, P(fu=165, fe=4, blade=1, torso=-8)),
               (1, P(blade=0.4))], False),
    'b3': (8, [(k / 8, P(fu=90 + 45 * k, fe=0, blade=1, torso=10 if k % 2 else 14, thrust=0.6,
                         ft=30, fk=30, bt=-30, bk=30, bu=-60 + 20 * k, be=40)) for k in range(9)], False),
    'b4': (10, [(0, P(CROUCH)), (0.15, P(CROUCH, torso=24, fu=-20, fe=40)),
                (0.35, P(ground=0, hy=-34, ft=60, fk=90, bt=20, bk=80, fu=150, fe=20, bu=140, be=30, torso=-6, thrust=1.0, eye=1.6)),
                (0.55, P(ground=0, hy=-34, ft=70, fk=100, bt=30, bk=90, fu=175, fe=5, bu=170, be=10, torso=-10, thrust=0.8, core=1.5)),
                (0.7, P(CROUCH, torso=34, head=10, fu=70, fe=10, bu=64, be=16, eye=2.0, core=1.6)),
                (0.9, P(CROUCH, torso=32, fu=66, fe=14, bu=60, be=20)), (1, P(CROUCH))], False),
    # --- crouch / air ---------------------------------------------------------------------------------
    'ca': (5, [(0, P(CROUCH)), (0.35, P(CROUCH, fu=20, fe=110)), (0.55, P(CROUCH, fu=82, fe=4, torso=20, eye=1.5, charge=1)),
               (0.8, P(CROUCH, fu=80, fe=6, torso=20)), (1, P(CROUCH))], False),
    'cb': (6, [(0, P(CROUCH)), (0.3, P(CROUCH, fu=150, fe=20, torso=4)), (0.55, P(CROUCH, fu=40, fe=10, torso=34, core=1.6, eye=1.6)),
               (0.85, P(CROUCH, fu=38, fe=12, torso=34, core=1.3)), (1, P(CROUCH))], False),
    'aa': (5, [(0, P(AIR)), (0.4, P(AIR, fu=20, fe=100, torso=10)), (0.6, P(AIR, fu=45, fe=0, torso=20, eye=1.6)),
               (0.85, P(AIR, fu=44, fe=2, torso=20)), (1, P(AIR))], False),
    'ab': (5, [(0, P(AIR)), (0.35, P(dict(AIR, ft=70, fk=100), torso=-4, thrust=0.6)),
               (0.6, P(dict(AIR, ft=52, fk=0, bt=-20, bk=60), torso=-12, fu=-40, fe=40, bu=-60, be=40, thrust=1.0, eye=1.6)),
               (1, P(dict(AIR, ft=50, fk=2, bt=-20, bk=60), torso=-12, fu=-40, fe=40, thrust=0.8))], False),
    # --- skills ----------------------------------------------------------------------------------------
    'rail': (14, [(0, P()), (0.14, P(fu=60, fe=30, torso=0)),
                  (0.22, P(fu=86, fe=0, cannon=1, torso=-2, ft=24, fk=30, bt=-26, bk=26)),
                  (0.55, P(fu=86, fe=0, cannon=1, charge=1, torso=-4, ft=26, fk=34, bt=-28, bk=30, eye=2.0, core=1.6, bu=40, be=80)),
                  (0.64, P(fu=90, fe=0, cannon=1, charge=0.6, torso=-16, hx=-3, ft=20, fk=30, bt=-30, bk=34, eye=2.0, core=1.4)),
                  (0.85, P(fu=88, fe=0, cannon=1, charge=0.1, torso=-8, hx=-2)), (1, P(fu=60, fe=40))], False),
    'drone': (10, [(0, P()), (0.3, P(fu=130, fe=20, bu=120, be=30, torso=-6, head=-12, eye=1.6, core=1.4)),
                   (0.55, P(fu=84, fe=0, bu=60, be=60, torso=10, eye=1.8)),
                   (0.75, P(fu=150, fe=10, bu=-50, be=20, torso=-2, core=1.8, eye=2.0, thrust=0.5)),
                   (1, P(core=1.2))], False),
    'ult': (8, [(0, P()), (0.35, P(fu=176, fe=0, bu=-30, be=60, torso=-6, head=-18, eye=2.0, core=1.6, thrust=0.4)),
                (0.7, P(fu=178, fe=0, bu=-34, be=56, torso=-8, head=-20, eye=2.0, core=1.9, thrust=0.7)),
                (1, P(fu=176, fe=0, bu=-30, be=60, torso=-6, head=-18, eye=2.0, core=1.6, thrust=0.4))], True),
    # --- Mk-III ------------------------------------------------------------------------------------------
    # Rocket Charge (run + A): a shoulder tackle on full thrust
    'dash': (8, [(0, P(CROUCH, torso=20, fu=-30, fe=110, bu=-40, be=100, thrust=0.5)),
                 (0.25, P(torso=40, head=-22, ft=44, fk=70, bt=-44, bk=34, fu=12, fe=118, bu=-70, be=50, thrust=1.0, eye=2.0, core=1.5)),
                 (0.6, P(torso=38, head=-20, ft=40, fk=60, bt=-40, bk=30, fu=30, fe=96, bu=-70, be=50, thrust=1.0, eye=2.0, core=1.6)),
                 (0.85, P(torso=22, head=-10, ft=26, fk=30, bt=-26, bk=24, fu=30, fe=80, thrust=0.4)),
                 (1, P())], False),
    # Magnetic Grapple (run + B): the claw flies out, reels them in, up overhead, and down
    'grab': (12, [(0, P()), (0.12, P(fu=-25, fe=70, torso=0, bu=-20, be=80)),
                  (0.25, P(fu=86, fe=0, torso=14, ft=26, bt=-24, eye=1.8)),
                  (0.4, P(fu=88, fe=0, torso=12, ft=26, bt=-24, eye=1.8)),
                  (0.52, P(fu=40, fe=80, torso=-6, head=-8, ft=10, bt=-16, core=1.4)),
                  (0.7, P(fu=170, fe=10, bu=165, be=18, torso=-10, head=-16, core=1.7, eye=2.0, thrust=0.4)),
                  (0.85, P(CLEGS, fu=60, fe=20, bu=55, be=26, torso=34, head=8, eye=2.0, core=1.8)),
                  (1, P(CLEGS, fu=58, fe=24, bu=52, be=30, torso=30))], False),
    # the victory: a fist to the sky, the core blazing
    'win': (10, [(0, P()), (0.35, P(fu=150, fe=40, bu=-20, be=70, torso=-4, head=-12, core=1.8, eye=2.0, thrust=0.3)),
                 (0.7, P(fu=162, fe=26, bu=-24, be=66, torso=-6, head=-14, core=2.0, eye=2.0, thrust=0.5)),
                 (1, P(fu=160, fe=30, bu=-22, be=68, torso=-5, head=-13, core=1.9, eye=2.0, thrust=0.4))], False),
    # OVERDRIVE: gathers itself, then throws its arms open as the core goes critical
    'od': (10, [(0, P()), (0.3, P(CROUCH, fu=-40, fe=110, bu=-50, be=110, core=1.6, eye=1.4, head=6)),
                (0.6, P(fu=70, fe=10, bu=-70, be=20, torso=-12, head=-18, core=2.0, eye=2.0, thrust=1.0, ft=20, bt=-22)),
                (1, P(core=1.7, eye=1.8, thrust=0.5))], False),
}
