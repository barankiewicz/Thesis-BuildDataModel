from imports import pd

pd.options.mode.chained_assignment = None

# LINES = ['189', '523', '509', '116', '190', '180', '112', '136',
#          '141', '186', '111', '503', '128', '162', '518',
#          '131', '182', '521', '158',
#          '105', '167', '517', '172', '191', '188',
#          '138', '154', '187', '504',
#          '117', '102', '107', '127', '106']
#LINES = ['179']
#LINES = ['525']
LINES = []
#LINES = ["401"]

BUS_STOP_RADIUS = 0.0007
CONST_LAT_SCALE = 1.58
LON_MRG = 0.00033
LAT_MRG = 0.00021

DEBUG = False
VERBOSE = False

LOCAL = False