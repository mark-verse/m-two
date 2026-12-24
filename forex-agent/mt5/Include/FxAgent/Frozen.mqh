//+------------------------------------------------------------------+
//| Frozen.mqh  The rule this build trades. Written by               |
//| python -m fxlab.freeze_ea after the judge's ruling. Do not edit.  |
//+------------------------------------------------------------------+
#ifndef FXA_FROZEN
#define FXA_FROZEN
#define FXA_FROZEN_ID     "B {'k': 1.5, 'stop': 0.75, 'last': 14} 7ebe2fe8cc"
#define FXA_LABEL         "B FAILED THE LOCKED EXAM. DEMO ONLY. FOR TESTING THE PROGRAM, NOT FOR PROFIT."
#define FXA_LABEL_SHORT   "B FAILED ITS EXAM - DEMO ONLY"
#define FXA_DEMO_ONLY     true      // locked: the agent refuses every account that is not a demo account
#define FXA_TARGET_MODE   0         // 0 none, 1 close all at +1%, 2 no new trades after +1%
#define FXA_LEGS          1
struct SLeg { string id; double a, b, c, d; };
void FrozenLegs(SLeg &leg[])
  {
   ArrayResize(leg, FXA_LEGS);
   leg[0].id = "B"; leg[0].a = 1.5; leg[0].b = 0.75; leg[0].c = 14; leg[0].d = 0;
  }
#endif
