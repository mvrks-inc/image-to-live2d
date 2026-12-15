#!/usr/bin/env python3
"""Export facial reactions from a production build for edition.py --actions-json.

The default set includes supported reactions from A to L, up to 12 motions
and 6 held expressions. Use --only B H to require just those reactions.
Inspect the generated files before packaging.
"""

import argparse
from collections import defaultdict
from pathlib import Path
import sys

from make_motion import cubism_json, make_motion, rig_info
import extra_reactions
import registration


# Each entry gives the tag, display names, performance and essential controls.
MOTIONS = {
    'A': ('custom_shadow_smile', '笑顔のまま目元に影', 'Shadowed smile',
          'Dips the chin as a shadow crosses the eyes, then closes them and smiles. For deadpan remarks.',
          ('EyeShadow', 'AngleY', 'MouthForm')),
    'B': ('custom_double_take', '二度見', 'Double take',
          'Glances sideways, turns back and takes a longer second look. For a surprising detail.',
          ('EyeBallX', 'AngleX')),
    'C': ('custom_blank_stare', '光の消えた目で首を傾ける', 'Blank stare',
          'The eyes lose their sparkle. The head tilts after a pause, then a blink breaks the stare. For disbelief.',
          ('EyeDull', 'AngleZ')),
    'D': ('custom_star_bounce', '星目で弾む', 'Starry-eyed bounce',
          'Dips briefly and springs up as the eyes sparkle with stars. For an exciting offer.',
          ('EyeStar', 'BodyLift')),
    'E': ('custom_tear_up', '涙をこらえてうつむく', 'Holding back tears',
          'Looks up with brimming eyes, closes them and lowers the chin. For gratitude or disappointment.',
          ('Tears', 'AngleY', 'EyeBallY')),
    'F': ('custom_sulk', 'すねて顔を背ける', 'Sulky glance',
          'Purses the lips and turns away, then looks back with just the eyes. For a playful protest.',
          ('EyeBallX', 'AngleX', 'MouthForm')),
    'G': ('custom_ear_flick', '笑って耳を動かす', 'Ear flick',
          'Smiles as the ears flick up in quick succession, followed by a smaller flick. For a compliment.',
          ('EarR', 'EarL', 'MouthForm')),
    **extra_reactions.MOTIONS,
}
MOTION_TAGS = frozenset(entry[0] for entry in MOTIONS.values())

# Held eye effects leave the blink, head and gaze free. The shadow includes
# the facial pose at its first peak, before the eyes close.
EXPRESSIONS = {
    'A': ('custom_eye_shadow', '目元の影', 'Shadowed eyes',
          'The eyes narrow under a soft shadow while a faint smile remains. For a pointed remark or quiet disbelief.',
          dict(EyeShadow=1., BrowY=-.33, BrowAngle=.43, Smile=.62, MouthForm=.4, MouthSize=.23,
               Lower=.92, IrisScale=-.2, PupilSize=-.15)),
    'C': ('custom_dull_eyes', '光の消えた瞳', 'Dull eyes',
          'The irises shrink and lose their sparkle while a slight smile remains. For quiet disbelief.',
          dict(EyeDull=1., IrisScale=-.41, PupilSize=-.59, Smile=-.14, MouthForm=.09)),
    'D': ('custom_star_eyes', '星目', 'Starry eyes',
          'Stars light up the eyes as the cheeks flush and a gentle smile appears. For excitement or admiration.',
          dict(EyeStar=1., Cheek=.88, IrisScale=.65, BrowY=.14, Smile=.12, MouthForm=.24, MouthSize=.27)),
    'E': ('custom_tears', '涙目', 'Tearful eyes',
          'Tears gather along the lower eyelids as the brows lift and the lips tighten. For gratitude or sadness.',
          dict(Tears=1., IrisScale=.4, PupilSize=.26, BrowY=.1, BrowAngle=.5, LidSlant=.45,
               Smile=.24, Cheek=.42, MouthForm=-.7, MouthSize=-.63)),
    **extra_reactions.EXPRESSIONS,
}

FPS = 30
FRAMES = 108

# (Frame, value) keys. A hold has two equal values. Each interval uses
# a restricted cubic Bézier with horizontal handles at both ends.
TRACKS = {
    'A': {
        'EyeShadow': [(0,0), (21,0), (27,1), (55,1), (64,0)],
        'BrowY': [(0,0), (21,0), (27,-.33), (55,-.33), (64,0)],
        'BrowAngle': [(0,0), (21,0), (27,.43), (55,.43), (64,0)],
        'Smile': [(0,0), (21,0), (27,.62), (47,.62), (53,.99), (68,.99), (74,.56), (88,.33), (107,0)],
        'MouthForm': [(0,0), (21,0), (27,.4), (55,.4), (66,.65), (78,.49), (107,0)],
        'MouthSize': [(0,0), (21,0), (27,.23), (54,.23), (68,.55), (85,.26), (107,0)],
        'Lower': [(0,0), (21,0), (27,.92), (55,.92), (64,0)],
        'IrisScale': [(0,0), (21,0), (27,-.2), (55,-.2), (64,0)],
        'PupilSize': [(0,0), (21,0), (27,-.15), (55,-.15), (64,0)],
        'AngleX': [(0,0), (17,1.3), (25,.6), (39,-1.2), (56,-2.6), (72,2.3), (85,-.7), (107,0)],
        'AngleY': [(0,0), (17,1.45), (22,.9), (32,-4.85), (47,-4.55), (55,-6.55), (67,2.42), (77,-1.05), (91,1), (107,0)],
        'AngleZ': [(0,0), (20,.9), (35,2.25), (49,2.1), (60,1.3), (71,-3.1), (87,-1.7), (107,0)],
        'BodyLift': [(0,0), (18,.04), (30,-.14), (53,-.18), (67,.14), (75,-.04), (91,.055), (107,0)],
        'Breath': [(0,0), (20,.19), (52,-.03), (80,.23), (107,0)],
        'EyeBallX': [(0,0), (15,.04), (23,0), (51,-.03), (75,.09), (107,0)],
        'EyeBallY': [(0,0), (20,0), (30,.25), (52,.19), (70,0)],
        'Cheek': [(0,0), (57,0), (67,.44), (77,.32), (107,0)],
        'Open': [(0,1), (47,1), (51,.24), (52,0), (68,0), (69,.24), (73,1)],
    },
    'B': {
        'MouthForm': [(0,0), (48,0), (56,-.59), (75,-.54), (96,0)],
        'MouthSize': [(0,0), (15,0), (23,-.240022), (32,-.23079), (43,0), (48,0), (55,-.867772), (70,-.840077), (78,-.701603), (91,-.147706), (107,0)],
        'Smile': [(0,0), (15,0), (23,-.247), (32,-.2375), (43,0), (48,0), (55,-.893), (70,-.8645), (78,-.722), (91,-.152), (107,0)],
        'BrowY': [(0,0), (15,0), (23,.058158), (32,.055921), (43,0), (48,0), (55,.210263), (70,.203553), (78,.17), (91,.035789), (107,0)],
        'BrowAsymmetry': [(0,0), (17,0), (26,.3), (39,.02), (50,.02), (59,.48), (77,.23), (97,0)],
        'IrisScale': [(0,0), (15,0), (23,-.221), (32,-.2125), (43,0), (48,0), (55,-.799), (70,-.7735), (78,-.646), (91,-.136), (107,0)],
        'PupilSize': [(0,0), (15,0), (23,-.16796), (32,-.1615), (43,0), (48,0), (55,-.60724), (70,-.58786), (78,-.49096), (91,-.10336), (107,0)],
        'EyeLight': [(0,0), (15,0), (23,.182), (32,.175), (43,0), (48,0), (55,.658), (70,.637), (78,.532), (91,.112), (107,0)],
        'Lower': [(0,0), (15,0), (23,-.08398), (32,-.08075), (43,0), (48,0), (55,-.30362), (70,-.29393), (78,-.24548), (91,-.05168), (107,0)],
        'TongueY': [(0,0), (15,0), (23,-.02184), (32,-.021), (43,0), (48,0), (55,-.07896), (70,-.07644), (78,-.06384), (91,-.01344), (107,0)],
        'EyeBallX': [(0,0), (15,0), (18,-.89), (27,-.73), (33,-.71), (37,.36), (46,.2), (49,-1), (61,-.99), (76,-.9), (81,.22), (90,.15), (107,0)],
        'EyeBallY': [(0,0), (14,-.09), (19,.09), (34,.11), (38,-.14), (47,-.06), (51,.2), (71,.12), (85,0)],
        'AngleX': [(0,0), (17,1.3), (26,-9.5), (31,-8.4), (35,-8.3), (43,2.2), (49,1.5), (56,-15.2), (62,-12.6), (69,-13.24), (77,-12.62), (91,2.35), (101,.45), (107,0)],
        'AngleZ': [(0,0), (18,.24), (27,-2.63), (37,-1.77), (45,1.8), (51,1.32), (58,-5.4), (65,-2.78), (74,-3.58), (80,-3.16), (93,.86), (107,0)],
        'AngleY': [(0,0), (17,-1.08), (26,.27), (33,.67), (41,-2.8), (48,-1.6), (56,3.8), (64,1.47), (73,1.6), (81,-1.4), (90,-1.48), (107,0)],
        'BodyAngleX': [(0,0), (20,0), (33,-.48), (48,.1), (54,0), (62,-.86), (74,-.69), (93,.21), (107,0)],
        'Shrug': [(0,0), (49,0), (58,.31), (68,.14), (87,0)],
        'BodyLift': [(0,0), (26,.06), (41,-.08), (49,-.07), (58,.2), (68,.07), (81,.06), (93,-.03), (107,0)],
        'Open': [(0,1), (36,1), (39,0), (40,0), (43,1), (81,1), (84,0), (85,0), (88,1)],
    },
    'C': {
        'EyeDull': [(0,0), (20,0), (24,1), (78,1), (83,0)],
        'EyeBallX': [(0,-.21), (15,.2), (21,0), (80,.01), (89,.28), (107,-.21)],
        'EyeBallY': [(0,.1), (16,-.1), (21,0), (68,0), (83,.23), (107,.1)],
        'AngleZ': [(0,-.492), (20,.492), (44,.492), (63,7.79), (70,7.216), (78,7.298), (93,-1.271), (107,-.492)],
        'AngleY': [(0,-.5), (17,.1), (24,-.9), (46,-.9), (65,-2.4), (79,-2.4), (87,.32), (107,-.5)],
        'AngleX': [(0,0), (18,.47), (45,.47), (65,-2.05), (77,-2.05), (98,.29), (107,0)],
        'BodyLift': [(0,0), (18,.0711), (24,.0237), (48,.0237), (72,-.0474), (88,.05925), (107,0)],
        'Breath': [(0,0), (20,.18), (49,.18), (72,-.04), (107,0)],
        'IrisScale': [(0,.02), (20,.03), (25,-.41), (78,-.41), (84,.02)],
        'PupilSize': [(0,.1), (20,.11), (25,-.59), (78,-.59), (84,.1)],
        'MouthForm': [(0,0), (20,.09), (49,.09), (71,.13), (82,.08), (107,0)],
        'BrowY': [(0,0), (17,.02058), (25,-.022638), (47,-.022638), (68,.02058), (107,0)],
        'Smile': [(0,0), (20,0), (24,-.14), (71,-.14), (81,0)],
        'Open': [(0,1), (76,1), (80,0), (82,0), (88,1)],
    },
    'D': {
        'EyeStar': [(0,0), (29,0), (34,1), (47,.74), (57,1), (69,.84), (76,1), (83,0)],
        'AngleY': [(0,-1.5), (19,-.24), (27,-4.3), (37,1.45), (45,-1.37), (56,.7), (68,-.8), (82,-2.1), (93,.21), (107,-1.5)],
        'AngleZ': [(0,0), (19,-1.6), (28,-1.1), (39,3.5), (53,2.4), (65,3.1), (82,.86), (91,-1.41), (107,0)],
        'AngleX': [(0,-1), (18,1.2), (31,-.5), (52,-1.2), (72,.8), (90,.1), (107,-1)],
        'BodyLift': [(0,0), (19,.0237), (27,-.1659), (38,.1422), (47,.0237), (55,.10665), (65,.053325), (82,-.088875), (93,.053325), (107,0)],
        'Shrug': [(0,0), (26,0), (39,.088704), (55,.044352), (76,.048384), (98,0)],
        'EyeBallX': [(0,-.33), (12,.04), (20,.01), (65,.02), (84,.04), (107,-.33)],
        'EyeBallY': [(0,-.28), (15,.09), (27,-.08), (39,.06), (70,.02), (85,-.01), (107,-.28)],
        'IrisScale': [(0,.03), (29,.04), (35,.67), (76,.62), (84,.03)],
        'BrowY': [(0,.012348), (19,.037044), (27,-.024696), (35,.148176), (68,.096726), (84,.065856), (107,.012348)],
        'MouthForm': [(0,0), (24,.02), (38,.18), (61,.12), (80,.23), (107,0)],
        'MouthSize': [(0,0), (25,.02), (39,.33), (69,.26), (85,.16), (107,0)],
        'Cheek': [(0,0), (27,0), (39,1), (72,.96), (100,0)],
        'Smile': [(0,0), (23,.04), (28,0), (33,-.29), (51,-.22), (74,-.14), (80,.64), (81,.98), (84,.98), (85,.64), (91,.12), (107,0)],
        'Open': [(0,1), (21,1), (25,0), (27,0), (32,1), (77,1), (80,.17), (81,0), (84,0), (85,.173), (86,.37), (90,1)],
    },
    'E': {
        'Tears': [(0,0), (14,0), (24,.48), (41,.94), (51,.97), (56,1), (62,0), (73,0), (82,.59), (90,.45), (104,0)],
        'AngleY': [(0,0), (14,.35), (29,1.2), (43,.85), (48,1.15), (55,.6), (67,-6.1), (76,-5.63), (87,-4.6), (100,-.1), (107,0)],
        'AngleZ': [(0,0), (21,.8), (45,2.1), (58,2.24), (73,-.1), (85,-1.65), (107,0)],
        'AngleX': [(0,0), (24,.8), (51,.82), (70,-1.75), (90,-1.1), (107,0)],
        'EyeBallX': [(0,.17), (11,.08), (15,-.45), (24,-.37), (28,.09), (41,.11), (46,.04), (52,.12), (73,.07), (88,.45), (96,.17)],
        'EyeBallY': [(0,.12), (12,.1), (18,.42), (26,.59), (53,.55), (61,-.14), (78,-.49), (89,-.2), (98,.14), (107,.12)],
        'IrisScale': [(0,0), (34,.42), (83,.32), (107,0)],
        'PupilSize': [(0,0), (36,.33), (49,.25), (56,.29), (96,0)],
        'BrowY': [(0,0), (24,.0833), (55,.1127), (65,-.0196), (84,.0294), (107,0)],
        'BrowAngle': [(0,0), (25,.4752), (43,.4968), (58,.5292), (83,.432), (107,0)],
        'MouthForm': [(0,0), (16,-.41), (29,-.73), (44,-.59), (49,-.75), (54,-.63), (59,-.78), (82,-.75), (94,-.38), (107,0)],
        'MouthSize': [(0,0), (23,-.54), (42,-.7), (50,-.55), (55,-.68), (60,-.61), (84,-.6), (107,0)],
        'BodyLift': [(0,0), (21,.0948), (34,.1422), (41,.0395), (46,.1264), (52,.1106), (57,.1817), (69,-.1896), (87,-.1422), (107,0)],
        'Shrug': [(0,0), (27,.0704), (42,.1088), (53,.1408), (62,.0576), (77,.0448), (107,0)],
        'Cheek': [(0,0), (30,.39), (50,.46), (81,.34), (107,0)],
        'LidSlant': [(0,0), (24,.36), (50,.48), (58,.31), (62,0), (74,0), (82,.31), (107,0)],
        'Smile': [(0,0), (27,.21), (47,.28), (55,.16), (62,.06), (73,.09), (82,.33), (107,0)],
        'Open': [(0,1), (49,1), (53,.87), (55,1), (60,0), (73,0), (81,.9), (89,1)],
    },
    'F': {
        'MouthForm': [(0,0), (13,0), (21,-.92), (31,-.83), (43,-.9), (51,-.98), (71,-.77), (85,-.57), (99,-.1), (107,0)],
        'MouthSize': [(0,0), (13,0), (23,-.9), (38,-.85), (53,-.99), (72,-.92), (81,-.74), (101,0)],
        'Smile': [(0,0), (15,0), (24,.55), (43,.54), (50,-.68), (68,-.6), (75,.48), (88,.37), (107,0)],
        'BrowY': [(0,0), (13,0), (23,-.1417), (35,-.130364), (52,-.138866), (70,-.110526), (82,-.104858), (94,-.045344), (107,0)],
        'BrowAngle': [(0,0), (13,0), (23,-.9699), (35,-.892308), (52,-.950502), (70,-.756522), (82,-.717726), (94,-.310368), (107,0)],
        'IrisScale': [(0,0), (13,0), (23,-.4), (35,-.368), (52,-.392), (70,-.312), (82,-.296), (94,-.128), (107,0)],
        'PupilSize': [(0,0), (13,0), (23,-.304), (35,-.27968), (52,-.29792), (70,-.23712), (82,-.22496), (94,-.09728), (107,0)],
        'EyeLight': [(0,0), (13,0), (23,-.378), (35,-.34776), (52,-.37044), (70,-.29484), (82,-.27972), (94,-.12096), (107,0)],
        'Lower': [(0,0), (13,0), (23,1), (35,.92), (52,.98), (70,.78), (82,.74), (94,.32), (107,0)],
        'TongueY': [(0,0), (13,0), (23,-.4816), (35,-.443072), (52,-.471968), (70,-.375648), (82,-.356384), (94,-.154112), (107,0)],
        'Cheek': [(0,0), (15,0), (27,.87), (53,.99), (77,.75), (87,.67), (107,0)],
        'LidSlant': [(0,0), (13,0), (23,-.940171), (35,-.864957), (52,-.921368), (70,-.733333), (82,-.695726), (94,-.300855), (107,0)],
        'EyeBallX': [(0,0), (11,.03), (20,0), (37,0), (42,1), (51,.86), (65,.61), (70,.64), (74,-.96), (80,-.92), (91,-.3), (99,.05), (107,0)],
        'EyeBallY': [(0,0), (14,0), (25,.16), (38,.12), (43,-.04), (55,-.28), (69,-.2), (75,.18), (86,.22), (107,0)],
        'AngleX': [(0,0), (12,-.4), (21,-1.61), (30,-.9), (39,-1.2), (43,-.44), (51,17.2), (59,14.5), (68,15.3), (79,14.65), (82,14.26), (96,-1.3), (107,0)],
        'AngleY': [(0,0), (12,1.47), (22,-3.42), (30,-2.52), (41,-2.88), (51,5.8), (58,3.55), (65,4.08), (75,1.15), (82,.47), (95,-1.09), (107,0)],
        'AngleZ': [(0,0), (15,.75), (26,-2.66), (39,-2.32), (45,-1.66), (53,8.35), (66,6.7), (79,5.6), (95,-1.76), (107,0)],
        'BodyAngleX': [(0,0), (17,0), (28,-.38), (41,-.32), (56,1.36), (72,1.19), (82,1.15), (99,-.07), (107,0)],
        'BodyLift': [(0,0), (11,.02), (24,-.08), (40,-.04), (51,.22), (60,.12), (77,.06), (96,-.02), (107,0)],
        'Shrug': [(0,0), (13,0), (21,.31), (41,.23), (52,.46), (63,.29), (81,.15), (100,0)],
        'Open': [(0,1), (16,1), (23,.86), (37,.87), (42,1), (46,.99), (50,0), (68,0), (74,.93), (85,.89), (101,1)],
    },
    'G': {
        'EarR': [(0,0), (17,-1), (26,-6), (31,11.8), (37,-1.8), (43,2.6), (46,.9), (50,7.5), (56,.4), (62,2.3), (71,1.4), (88,-.8), (107,0)],
        'EarL': [(0,0), (18,-.5), (28,-5), (33,10.2), (39,-1.3), (44,2.1), (50,1), (53,5.4), (58,.4), (66,2.6), (75,1.3), (91,-.4), (107,0)],
        'AngleX': [(0,.45), (16,-1.3), (25,-.45), (37,2.6), (54,1.5), (68,.3), (88,-1.1), (107,.45)],
        'AngleY': [(0,-.2), (18,.4), (26,-3.2), (35,2.2), (43,-.3), (53,1.45), (62,.42), (74,-1.25), (86,-.25), (107,-.2)],
        'AngleZ': [(0,-.35), (17,.35), (27,1.35), (39,4.3), (52,3.7), (60,4.4), (79,-1.12), (97,.17), (107,-.35)],
        'BodyLift': [(0,0), (15,.02), (26,-.3), (35,.39), (44,.09), (55,.26), (72,-.09), (90,.04), (107,0)],
        'BodyAngleX': [(0,0), (26,-.06), (41,.18), (65,.12), (85,-.04), (107,0)],
        'Shrug': [(0,0), (27,0), (35,.23), (44,.06), (54,.15), (75,0)],
        'Breath': [(0,0), (19,.21), (34,.1), (65,-.22), (87,-.1), (107,0)],
        'EyeBallX': [(0,.16), (13,-.32), (18,-.35), (24,.05), (58,0), (80,-.15), (107,.16)],
        'EyeBallY': [(0,.02), (10,.03), (16,.17), (24,0), (62,.06), (72,-.11), (98,.01), (107,.02)],
        'MouthForm': [(0,.02), (15,.02), (23,.16), (31,.42), (52,.36), (63,.4), (83,.25), (107,.02)],
        'MouthSize': [(0,.03), (20,.05), (30,.54), (44,.35), (51,.62), (68,.38), (86,.25), (107,.03)],
        'TongueY': [(0,0), (27,0), (34,.44), (60,.32), (70,0)],
        'BrowY': [(0,.04), (15,.2), (25,0), (35,.18), (58,.15), (75,.1), (107,.04)],
        'Cheek': [(0,.03), (19,.05), (33,.58), (57,.62), (87,.25), (107,.03)],
        'Open': [(0,1), (23,1), (26,.83), (29,.195), (30,0), (58,0), (59,.195), (64,1), (85,1), (88,0), (92,1)],
        'Smile': [(0,.02), (24,.05), (29,1), (57,1), (66,.43), (84,.33), (88,.08), (107,.02)],
        'Lower': [(0,0), (24,.18), (33,.32), (62,.38), (83,.18), (107,0)],
    },
    **extra_reactions.TRACKS,
}


def required_controls(info):
    return ['Param' + key for key in ('EyeLOpen', 'EyeROpen', *info[-1])]


def expand(tracks):
    """Share keys between matching eyelids while keeping separate Cubism IDs."""
    for name, keys in tracks.items():
        if name in ('Open', 'Lower', 'Smile'):
            for side in 'LR':
                yield 'ParamEye' + side + name, keys
        else:
            yield 'Param' + name, keys


def clip(value, bounds):
    lo, hi = bounds
    return max(lo, min(hi, value))


def poses(code, available):
    frames = defaultdict(dict)
    for axis, keys in expand(TRACKS[code]):
        if axis not in available:
            continue
        values = [(frame, clip(value, available[axis])) for frame, value in keys]
        if len({value for _, value in values}) < 2:
            continue
        for frame, value in values:
            frames[frame][axis] = value
        frames[FRAMES][axis] = values[-1][1]
    return dict(fps=FPS, interpolation='ease', poses=[
        dict(t=frame/FPS, **frames[frame]) for frame in sorted(frames)])


def expression(strengths, available):
    return dict(Type='Live2D Expression', FadeInTime=.22, FadeOutTime=.32,
                Parameters=[dict(Id=axis, Value=clip(value, available[axis]), Blend='Overwrite')
                            for axis, value in expand(strengths) if axis in available])


def export(build, out, only=None, *, allow_empty=False, include=()):
    """Export supported reactions. Use include to require particular controls or only for an exact selection."""
    build = Path(build).resolve(strict=True)
    out = Path(out)
    if out.resolve().is_relative_to(build):
        raise ValueError('Save the actions outside the production build')
    model, = (build / 'export').glob('*.model3.json')
    rig = build / 'ranges.json'
    ids, bounds, blocked, _ = rig_info(model, rig)
    blocked.add('ParamMouthOpenY')
    available = {k: v for k, v in bounds.items() if k in ids and k not in blocked and v[0] < v[1]}
    actions = dict(expressions={}, motions={})
    files = {}
    reported = set()

    def add(kind, meta, material):
        tag, ja, en, description, _ = meta
        motion = kind == 'motions'
        name = tag.removeprefix('custom_') + ('.motion3.json' if motion else '.exp3.json')
        spec = dict(File=name, Label=dict(ja=ja, en=en), Description=description)
        if motion:
            spec['Role'] = 'any'
        actions[kind][tag] = spec
        files[name] = material

    requested = dict.fromkeys([*(only or ()), *include])
    codes = requested if only else dict.fromkeys([*MOTIONS, *requested])
    for code in codes:
        info = MOTIONS[code]
        spec = poses(code, available)
        active = set(spec['poses'][0]) if spec['poses'] else set()
        missing = set(required_controls(info)) - active
        if missing:
            message = f"{code} {info[0]} needs controls: {', '.join(sorted(missing))}"
            if code in requested:
                raise ValueError(message)
            print('Skipping ' + message, file=sys.stderr)
            continue
        add('motions', info, make_motion(model, spec, rig, reported))
        if code in EXPRESSIONS:
            face = EXPRESSIONS[code]
            add('expressions', face, expression(face[-1], available))

    if not files:
        if allow_empty:
            return None
        raise ValueError('No supported reactions for this model')
    registration.rules(actions, out)
    out.mkdir(parents=True, exist_ok=False)
    for name, obj in files.items():
        (out / name).write_text(cubism_json(obj) + '\n', encoding='utf-8')
    path = out / 'actions.json'
    path.write_text(cubism_json(actions) + '\n', encoding='utf-8')
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__,
                                     epilog=' | '.join(f'{k} {v[2]}' for k, v in MOTIONS.items()))
    parser.add_argument('build', type=Path, help='Production build containing export/ and ranges.json')
    parser.add_argument('--out', type=Path, required=True, help='New directory for the action files')
    parser.add_argument('--only', nargs='+', choices=MOTIONS, type=str.upper,
                        help='Export just the selected motions with their paired expressions. Require their controls')
    args = parser.parse_args()
    try:
        path = export(args.build, args.out, args.only)
    except (KeyError, TypeError, ValueError, OSError) as exc:
        parser.error(str(exc))
    print(f'Use edition.py --actions-json "{path}"')


if __name__ == '__main__':
    main()
