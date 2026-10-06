/*
 * Here we implement gsmhr_decoder_create() and gsmhr_decoder_reset()
 * functions: allocation and initialization of full speech decoder state.
 */

#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include "tw_gsmhr.h"
#include "typedefs.h"
#include "namespace.h"
#include "dec_state.h"
#include "dtx_const.h"

struct gsmhr_decoder_state *gsmhr_decoder_create(void)
{
	struct gsmhr_decoder_state *st;

	st = malloc(sizeof(struct gsmhr_decoder_state));
	if (st)
		gsmhr_decoder_reset(st);
	return st;
}

void gsmhr_decoder_reset(struct gsmhr_decoder_state *st)
{
	int i;

	memset(st, 0, sizeof(struct gsmhr_decoder_state));
	gsmhr_rxfe_reset(&st->rxfe);
	for (i = 0; i < 4; i++) {
		st->plSubfrEnergyMem[i] = 80;
		st->swLevelMem[i] = -72;
	}
	st->swRxDTXState = CNINTPER - 1;
	st->is_homed = 1;
}
