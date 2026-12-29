"""Reference dimensions of the 1965 VW 1200 Sedan (Typ 11), in metres, Blender axes.

    +X = car left (driver, left-hand drive)   -Y = front   +Z = up   ground z = 0   mid wheelbase y = 0

OFFICIAL values come from the Volkswagen Newsroom data sheet and the 1961-65 workshop manual "Technical Data"
(see docs/ASSETS.md). ESTIMATE values were read off the reference body shape or are well-known approximate
dimensions of the car; they are placement guides, not factory numbers.
Every module takes its positions from here so that parts made separately still fit each other.
"""
import math

# ---------------------------------------------------------------- OFFICIAL
WHEELBASE = 2.400
TRACK_FRONT = 1.305
TRACK_REAR = 1.288
LENGTH = 4.070            # over the bumpers
WIDTH = 1.540
HEIGHT = 1.500            # unladen
GROUND_CLEARANCE = 0.152  # laden, lowest point
TYRE_DIAMETER = 0.643     # 5.60-15 crossply
RIM_DIAMETER = 0.381      # 15 in bead seat
RIM_WIDTH = 0.1016        # 4J
ROLLING_RADIUS = 0.309
BRAKE_DRUM_INNER_DIAMETER = 0.230
WHEEL_BOLTS = 5           # five lug bolts on a 205 mm circle
WHEEL_BOLT_CIRCLE = 0.205
STEERING_LOCK_INNER = math.radians(34.0)
STEERING_LOCK_OUTER = math.radians(28.0)
STEERING_RATIO = 14.34
DOOR_WIDTH = 0.950
DOOR_OPENING_ANGLE = math.radians(80.0)
ENGINE_BORE, ENGINE_STROKE = 0.077, 0.064   # 1,192 cc, 34 hp (DIN)
FAN_RATIO = 1.8           # fan / generator turns per crankshaft turn
KINGPIN_INCLINATION = math.radians(4.0 + 20.0 / 60.0)
CAMBER_FRONT = math.radians(40.0 / 60.0)
CASTER = math.radians(2.0)
REAR_SPRING_PLATE_ANGLE_UNLADEN = math.radians(17.5)

# ---------------------------------------------------------------- derived from the official values
FRONT_AXLE_Y = -WHEELBASE / 2
REAR_AXLE_Y = WHEELBASE / 2
WHEEL_Z = TYRE_DIAMETER / 2                     # wheel centre height (tyre drawn unladen, touching the ground)
WHEEL_FRONT_X = TRACK_FRONT / 2
WHEEL_REAR_X = TRACK_REAR / 2
WHEEL_CENTERS = {
    "front_left": (WHEEL_FRONT_X, FRONT_AXLE_Y, WHEEL_Z), "front_right": (-WHEEL_FRONT_X, FRONT_AXLE_Y, WHEEL_Z),
    "rear_left": (WHEEL_REAR_X, REAR_AXLE_Y, WHEEL_Z), "rear_right": (-WHEEL_REAR_X, REAR_AXLE_Y, WHEEL_Z),
}
FRONT_BUMPER_FACE_Y = -1.940                    # front-most point of the car
REAR_BUMPER_FACE_Y = FRONT_BUMPER_FACE_Y + LENGTH   # +2.130, rear-most point

# ---------------------------------------------------------------- ESTIMATE: tyre and wheel details
TYRE_SECTION_WIDTH = 0.147      # 5.60-15 on a 4J rim
WHITEWALL_INNER_R, WHITEWALL_OUTER_R = 0.222, 0.252    # narrow whitewall band on the outer sidewall
HUBCAP_DIAMETER = 0.250         # chrome domed cap
WHEEL_OFFSET = 0.040            # ET40: mounting face 40 mm outboard of the rim centre line

# ---------------------------------------------------------------- ESTIMATE: body envelope (from the reference shape)
BODY_HALF_WIDTH = WIDTH / 2     # at the fender crowns
BODY_FRONT_Y = -1.800           # nose of the body (hood lip / apron)
BODY_REAR_Y = 1.990             # tail of the body (rear apron)
CABIN_HALF_WIDTH_INNER = 0.640  # inner trim at shoulder height
SILL_Z = 0.270                  # lower edge of the body sides / door bottom
BELT_Z = 0.950                  # lower edge of the side windows
ROOF_INNER_Z = 1.440            # headliner at the highest point
WINDSHIELD_BASE = (0.0, -0.600, 1.040)   # centre of the lower windshield edge
REAR_WINDOW_BASE = (0.0, 1.110, 1.060)   # centre of the lower rear-window edge
DOOR_FRONT_Y, DOOR_REAR_Y = -0.605, 0.345       # door shut lines (0.950 m apart)
DOOR_HINGE = (0.715, -0.600, 0.620)             # a point on the driver-door hinge line (vertical axis)

# ---------------------------------------------------------------- ESTIMATE: platform (chassis)
FLOOR_Z = 0.215                 # top of the floor pan under the seats
FLOOR_BOTTOM_Z = 0.205
FLOOR_HALF_WIDTH = 0.640
FLOOR_FRONT_Y, FLOOR_REAR_Y = -0.930, 0.800     # toe board to the rear torsion-bar tube
TUNNEL_TOP_Z = 0.385
TUNNEL_HALF_WIDTH_TOP, TUNNEL_HALF_WIDTH_BASE = 0.065, 0.095
FRAME_HEAD_Y = -1.300           # front end of the backbone where the axle beam bolts on
REAR_TORSION_TUBE = (0.0, 0.800, 0.350)         # centre of the transverse tube; spring plates trail back to the axle
FRAME_FORK_END_Y = 1.330        # fork tips that carry the gearbox, just behind the rear axle line

# ---------------------------------------------------------------- ESTIMATE: front axle (link-pin, torsion bars)
AXLE_BEAM_Y = FRONT_AXLE_Y - 0.150              # tubes sit ahead of the wheel centres by the trailing-arm length
AXLE_TUBE_DIAMETER = 0.050
AXLE_TUBE_UPPER_Z, AXLE_TUBE_LOWER_Z = 0.395, 0.275
AXLE_TUBE_HALF_LENGTH = 0.470
TRAILING_ARM_LENGTH = 0.150

# ---------------------------------------------------------------- ESTIMATE: drivetrain
AXLE_CENTER_Z = WHEEL_Z                         # swing-axle tubes leave the gearbox at wheel-centre height
CRANK_Z = 0.340                                 # crankshaft axis height
ENGINE_FLANGE_Y = REAR_AXLE_Y + 0.165           # engine / bell-housing mating plane
ENGINE_REAR_Y = 1.900                           # rear-most engine point (crank pulley, exhaust)
ENGINE_HALF_WIDTH = 0.370                       # over the rocker covers
ENGINE_BOTTOM_Z = 0.185                         # sump plate
ENGINE_TOP_Z = 0.760                            # top of the air cleaner
GEARBOX_NOSE_Y = 0.850                          # front end of the gearbox nose cone, behind the torsion-bar tube

# ---------------------------------------------------------------- ESTIMATE: interior
STEERING_WHEEL_CENTER = (0.275, -0.352, 0.883)
STEERING_AXIS = (0.0, 0.9217, 0.3879)           # from the hub towards the driver (unit vector); the column passes under the dash lip
STEERING_WHEEL_DIAMETER = 0.400
STEERING_BOX = (0.275, -1.300, 0.484)           # where the column meets the steering box on the upper axle tube
FIREWALL_Y = -0.930                             # front bulkhead / toe board: the column tube ends here inside the cabin
FRONT_SEAT_X = 0.315                            # seat centre line (mirror for the passenger)
FRONT_SEAT_WIDTH = 0.470
FRONT_SEAT_Y = (-0.330, 0.370)                  # front edge of the cushion, rear of the backrest top
SEAT_CUSHION_TOP_Z = 0.530
FRONT_BACKREST_TOP_Z = 1.010
REAR_SEAT_Y = (0.480, 1.000)                    # front edge of the cushion, base of the backrest
REAR_BACKREST_TOP = (1.240, 0.980)              # (y, z) of the top edge of the rear backrest
REAR_SEAT_HALF_WIDTH = 0.600
DASH_FACE_Y = -0.480                            # painted dashboard face
DASH_Z = (0.800, 1.030)                         # lower lip, top edge at the windshield
GEAR_LEVER_BASE = (0.0, -0.250, TUNNEL_TOP_Z)
HANDBRAKE_BASE = (0.0, 0.130, TUNNEL_TOP_Z)
PEDALS_Y = -0.800

# ---------------------------------------------------------------- ESTIMATE: lamps and trim anchor points (left side)
HEADLIGHT_CENTER = (0.488, -1.630, 0.649)       # centre of the opening in the fender
HEADLIGHT_AXIS = (0.034, -0.903, 0.429)         # outward normal of the sloping lens and chrome rim (unit vector)
HEADLIGHT_RIM_DIAMETER = 0.224                  # chrome ring; the lens is a 7 in (178 mm) unit behind sloping glass
HEADLIGHT_HOLE_DIAMETER = 0.206                 # opening in the fender that the ring covers
FRONT_INDICATOR_CENTER = (0.486, -1.289, 0.846)
TAILLIGHT_CENTER = (0.541, 1.742, 0.557)
BUMPER_Z = 0.405                                # centre line of both bumper blades
FRONT_BUMPER_HALF_WIDTH, REAR_BUMPER_HALF_WIDTH = 0.685, 0.715
WIPER_PIVOTS = ((0.250, -0.585, 1.045), (-0.215, -0.585, 1.045))
WINDSHIELD_NORMAL = (0.0, -0.815, 0.579)        # outward normal of the windshield (wiper spindle axis)
FRONT_PLATE_CENTER = (0.0, -1.905, 0.330)       # licence plate under the front bumper
REAR_PLATE_CENTER = (0.0, 1.905, 0.640)         # licence plate on the engine lid, under its lamp
DOOR_HANDLE_CENTER = (0.757, 0.215, 0.815)      # driver door outside handle
MIRROR_BASE = (0.742, -0.560, 0.975)            # driver door mirror stalk, on the door near the vent window
ANTENNA_BASE = (0.600, -0.800, 0.880)           # telescopic aerial on the left front quarter panel
HOOD_HANDLE_CENTER = (0.0, -1.640, 0.640)       # chrome handle at the nose of the front hood
ENGINE_LID_HANDLE_CENTER = (0.0, 1.930, 0.560)  # handle with lock at the bottom of the engine lid
HORN_GRILLE_CENTER = (0.370, -1.685, 0.491)     # oval grille under each headlight
HORN_GRILLE_NORMAL = (0.031, -0.932, 0.362)
HORN_GRILLE_SIZE = (0.090, 0.068)               # opening in the fender, major x minor
EXHAUST_TIP_X = 0.190                           # the two tailpipes leave under the rear apron at x = +-0.190
EXHAUST_TIP_Z = 0.225
EXHAUST_TIP_Y = 2.030                           # rear end of the tailpipes

# ---------------------------------------------------------------- anchors measured on the fitted body surfaces
# model/fusca/body.py writes them when the body is built; when present they replace the estimates above.
import json as _json
import os as _os

_anchors = _os.path.join(_os.path.dirname(_os.path.abspath(__file__)), "..", "data", "anchors.json")
if _os.path.exists(_anchors):
    def _tuple(v):
        return tuple(_tuple(x) for x in v) if isinstance(v, list) else v
    for _key, _value in _json.load(open(_anchors)).items():
        globals()[_key] = _tuple(_value)
