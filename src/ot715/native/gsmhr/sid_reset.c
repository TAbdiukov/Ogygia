/*
 * The function in this module implements reset of HRv1 SID codeword,
 * for rejuvenating SID frames that may have been corrupted, but were still
 * accepted as valid SID.
 */

#include <stdint.h>
#include <string.h>
#include "tw_gsmhr.h"

void gsmhr_ts101318_set_sid_codeword(uint8_t *payload)
{
	payload[4] |= 0x7F;
	memset(payload + 5, 0xFF, 9);
}
