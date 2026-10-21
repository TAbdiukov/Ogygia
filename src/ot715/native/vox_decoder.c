/* Original w5200emu adapter for the separately licensed Themyscira decoder.
 * No original Alcatel firmware, PC Suite code or binary is linked here. */
#include <stdint.h>
#include <stdlib.h>
#include "gsmhr/tw_gsmhr.h"

#if defined(_WIN32)
#define API __declspec(dllexport)
#else
#define API __attribute__((visibility("default")))
#endif

void ot715_gsmhr_decode_frame16(struct gsmhr_decoder_state *, const int16_t *, int16_t *);

API uint32_t ot715_vox_abi(void) { return 2; }

/* Presentation-only state for consecutive accepted native speech frames.
 * It is never saved: an accepted encoded prefix can recreate it after load. */
API struct gsmhr_decoder_state *ot715_vox_decoder_create(void)
{
    return gsmhr_decoder_create();
}

API void ot715_vox_decoder_destroy(struct gsmhr_decoder_state *state)
{
    free(state);
}

API int ot715_vox_decoder_frame(struct gsmhr_decoder_state *state,
                                const int16_t *parameters, int16_t *pcm)
{
    /* Reject malformed parameters before changing the retained codec state. */
    if (!state || !parameters || !pcm || gsmhr_check_decoder_params(parameters) < 0)
        return -1;
    ot715_gsmhr_decode_frame16(state, parameters, pcm);
    return 0;
}

/* Replay one independent clip from reset. State never crosses this ABI. */
API int ot715_vox_decode_parameters(const int16_t *parameters, uint32_t frames,
                                   int16_t *pcm, uint32_t full_precision)
{
    struct gsmhr_decoder_state *state;
    uint32_t i;
    if (!parameters || !pcm || !frames || frames > 65535 || full_precision > 1)
        return -1;
    for (i = 0; i < frames; i++)
        if (gsmhr_check_decoder_params(parameters + i * 22) < 0)
            return -1;
    state = gsmhr_decoder_create();
    if (!state)
        return -2;
    for (i = 0; i < frames; i++) {
        if (full_precision)
            ot715_gsmhr_decode_frame16(state, parameters + i * 22, pcm + i * 160);
        else
            gsmhr_decode_frame(state, parameters + i * 22, pcm + i * 160);
    }
    free(state);
    return 0;
}
