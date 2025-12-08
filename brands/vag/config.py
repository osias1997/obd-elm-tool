# brands/vag/config.py

from typing import Dict

VIN_DID = "F190"
DEFAULT_CODING_DID = "F1A2"

ECUS: Dict[str, Dict[str, int]] = {
    "01_ECM":                   {"req": 0x07E0,     "res": 0x07E8},
    "001_ECM":                  {"req": 0x17FC0076, "res": 0x17FE0076},
    "51_E_Drivetrain":          {"req": 0x17FC007C, "res": 0x17FE007C},
    "03_ABS_ESP":               {"req": 0x0713,     "res": 0x077D},
    "6C_Rear_Camera":           {"req": 0x0769,     "res": 0x07D3},
    "C6_EV_OBC":                {"req": 0x0744,     "res": 0x07AE},
    "23_BKV":                   {"req": 0x073B,     "res": 0x07A5},
    "D6_Headlight_Left":        {"req": 0x17FC0096, "res": 0x17FE0096},
    "D7_Headlight_Right":       {"req": 0x17FC0097, "res": 0x17FE0097},
    "16_Steering_Wheel":        {"req": 0x070C,     "res": 0x0776},
    "15_SRS_Airbag":            {"req": 0x0715,     "res": 0x077F},
    "75_SOS_MODULE":            {"req": 0x0767,     "res": 0x07D1},
    "44_EPS":                   {"req": 0x0712,     "res": 0x077C},
    "69_AHF_Trailer":           {"req": 0x0741,     "res": 0x07B1},
    "AC_SCR":                   {"req": 0x0794,     "res": 0x072A},
    "8C_BECM":                  {"req": 0x07ED,     "res": 0x07E5},
    "55_AFS_Light":             {"req": 0x0754,     "res": 0x07BE},
    "42_Driver_Door_Module":    {"req": 0x074A,     "res": 0x07B4},
    "52_Pass_Door_Module":      {"req": 0x074B,     "res": 0x07B5},
    "02_TCM":                   {"req": 0x07E1,     "res": 0x07E9},
    "17_IPC":                   {"req": 0x0714,     "res": 0x077E},
    "19_Gateway":               {"req": 0x0710,     "res": 0x077A},
    "09_BCM":                   {"req": 0x070E,     "res": 0x0778},
    "13_ACC":                   {"req": 0x0757,     "res": 0x07C1},
    "A5_Front_Sensors":         {"req": 0x074F,     "res": 0x07B9},
}
