#ifndef __DTX_DEC
#define __DTX_DEC

#include "typedefs.h"
#include "tw_gsmhr.h"

/*________________________________________________________________________
 |                                                                        |
 |                      Function Prototypes                               |
 |________________________________________________________________________|
*/

Longword linInterpSid(Longword L_New, Longword L_Old, Shortword swDtxState);

Shortword linInterpSidShort(Shortword swNew, Shortword swOld,
			    Shortword swDtxState);

void Init_CN_interpolation(struct gsmhr_decoder_state *st, Shortword deco_mode,
			   const Shortword *pswNewKs);

Shortword CN_Interpolate_R0(struct gsmhr_decoder_state *st, Shortword new_R0);

void CN_Interpolate_LPC(struct gsmhr_decoder_state *st, Shortword *pswNewKs);

#endif
