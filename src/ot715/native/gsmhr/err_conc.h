#ifndef __ERR_CONC
#define __ERR_CONC

#include "typedefs.h"
#include "tw_gsmhr.h"

/*_________________________________________________________________________
 |                                                                         |
 |                            Function Prototypes                          |
 |_________________________________________________________________________|
*/

  Shortword level_calc(Shortword swInd, Longword *pl_en);

  void   level_estimator_det(struct gsmhr_decoder_state *st,
                                Shortword *pswLevelMean,
                                Shortword *pswLevelMax);

  void   level_estimator_upd(struct gsmhr_decoder_state *st,
                                Shortword pswDecodedSpeechFrame[]);

  void   signal_conceal_sub(Shortword pswPPFExcit[],
                     Shortword ppswSynthAs[], Shortword pswSynthFiltState[],
                       Shortword pswLtpStateOut[], Shortword pswPPreState[],
                                Shortword swLevelMean, Shortword swLevelMax,
                            Shortword swErrorFlag1, Shortword swMuteFlagOld,
                            Shortword *pswMuteFlag, Shortword swMutePermit);

#endif
