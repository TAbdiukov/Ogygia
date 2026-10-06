/*
 * Here we implement gsmhr_rxfe_create() function: allocation of a
 * free-standing RxFE state structure, used for our TFO transform.
 */

#include <stdint.h>
#include <stdlib.h>
#include "tw_gsmhr.h"
#include "typedefs.h"
#include "namespace.h"
#include "rxfe.h"

struct gsmhr_rxfe_state *gsmhr_rxfe_create(void)
{
	struct gsmhr_rxfe_state *st;

	st = malloc(sizeof(struct gsmhr_rxfe_state));
	if (st)
		gsmhr_rxfe_reset(st);
	return st;
}
