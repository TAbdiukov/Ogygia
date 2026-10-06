/*
 * This library-internal header file provides definition for
 * struct gsmhr_decoder_state, the state structure for our speech
 * decoder engine - the full endpoint version, as opposed to TFO
 * transform.
 */

#ifndef dec_state_h
#define dec_state_h

#include "typedefs.h"
#include "rxfe.h"

#define  LTP_LEN      147              /* 147==0x93 length of LTP history */

struct gsmhr_decoder_state {
	struct gsmhr_rxfe_state rxfe;
	int is_homed;
	/* state variables from err_conc.c */
	Longword plSubfrEnergyMem[4];
	Shortword swLevelMem[4];
	/* state variables from sp_dec.c */
	Shortword gswPostFiltAgcGain;
	Shortword gpswPostFiltStateNum[NP];
	Shortword gpswPostFiltStateDenom[NP];
	Shortword swPostEmphasisState;
	Shortword pswSynthFiltState[NP];
	Shortword pswOldFrmKsDec[NP];
	Shortword pswOldFrmAsDec[NP];
	Shortword pswOldFrmPFNum[NP];
	Shortword pswOldFrmPFDenom[NP];
	Shortword swOldR0Dec;
	Shortword pswLtpStateBaseDec[LTP_LEN + S_LEN];
	Shortword pswPPreState[LTP_LEN + S_LEN];
	Shortword swMuteFlagOld;
	/* comfort noise interpolation */
	Shortword swRxDTXState;
	Shortword swR0OldCN;
	Longword pL_OldCorrSeq[NP + 1];
	Longword pL_NewCorrSeq[NP + 1];
	Longword pL_CorrSeq[NP + 1];
};

#endif
