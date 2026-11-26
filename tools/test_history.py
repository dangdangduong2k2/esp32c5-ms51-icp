#!/usr/bin/env python3
"""Exercise the actual MS51 history recording block through repeated HCF events."""
from pathlib import Path
import os
import re
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
source = (root / 'MS51_code/260502 add PIN/main.c').read_text(encoding='utf-8')
header = (root / 'MS51_code/260502 add PIN/header.h').read_text(encoding='utf-8')
capacity = int(re.search(r'#define HIS_MAX\s+(\d+)', header).group(1))
assert capacity == 30  # Public config and both consumers use L00..L29.
start = source.index('\n\tif (hcf_mode_timeout)\n', source.index('void countdown_timer(void)'))
end = source.index('\nvoid open_time_t(void)', start)
# Include the unmodified production branch and function closing brace.
prefix = r'''
#include <stdint.h>
#include <assert.h>
#include <stdio.h>
#include <string.h>
#define HIS_MAX 30
#define COOL 0
#define CL 0
struct config {
    uint16_t time[2][2];
    uint8_t sig_index;
    uint32_t sig_count[HIS_MAX];
    uint8_t protected_settings[217];
} eData, saved;
uint8_t hcf_mode_timeout, elapsed;
uint32_t count_log;
int RED, GREEN, tick_sig, commits;
void TM1650_number(int *display, uint16_t value) { (void)display; (void)value; }
void TM1650_string(int *display, const char *value) { (void)display; (void)value; }
int tick_timeout(int *timer, int ms) { (void)timer; assert(ms == 100); return elapsed; }
void AP_EEPROM_Commit(void) { saved = eData; commits++; }
void record_step(void) {
    uint8_t i;
    static uint8_t lock_reset_value = 0;
    static uint8_t lock_increase_sig_index = 1;
'''
checks = r'''
void finish_event(uint32_t duration) {
    hcf_mode_timeout = 1; elapsed = 0; record_step();
    count_log = duration;
    hcf_mode_timeout = 0; record_step();
}
void unchanged_settings(void) {
    for (int i = 0; i < 217; ++i) assert(eData.protected_settings[i] == 0xa5);
    assert(eData.time[0][0] == 123 && eData.time[1][1] == 456);
}
int main(int argc, char **argv) {
    memset(&eData, 0, sizeof(eData));
    memset(eData.protected_settings, 0xa5, sizeof(eData.protected_settings));
    eData.time[0][0] = 123; eData.time[1][1] = 456;
    // A fresh process below models a real reboot: function statics reset,
    // while the EEPROM image from the previous run is retained.
    uint32_t first = 1;
    if (argc == 3) {
        FILE *f = fopen(argv[1], "rb"); assert(f);
        assert(fread(&eData, sizeof(eData), 1, f) == 1); fclose(f);
        first = eData.sig_count[0] + 1;
        assert(first >= 30 && first <= 32);
    }
    record_step(); assert(commits == 0); // idle boot is not a history event
    for (uint32_t n = first; n <= 320; ++n) {
        finish_event(n);
        for (uint32_t i = 0; i < HIS_MAX; ++i)
            assert(eData.sig_count[i] == (n > i ? n - i : 0));
        assert(eData.sig_index <= HIS_MAX - 1);
        assert(memcmp(&eData, &saved, sizeof(eData)) == 0);
        unchanged_settings();
        int previous_commits = commits;
        record_step(); record_step();
        assert(commits == previous_commits); // commit only once at event end
        if (argc == 2 && n >= 29 && n <= 31) {
            char filename[1024];
            snprintf(filename, sizeof(filename), "%s/%u.bin", argv[1], (unsigned)n);
            FILE *f = fopen(filename, "wb"); assert(f);
            assert(fwrite(&saved, sizeof(saved), 1, f) == 1); fclose(f);
        }
    }
    // Existing full data must shift correctly even with an old wrapped index
    // or invalid persisted metadata. No migration should clear surviving data.
    for (int index = 0; index <= 255; ++index) {
        eData.sig_index = (uint8_t)index;
        for (int i = 0; i < HIS_MAX; ++i) eData.sig_count[i] = 1000 - i;
        finish_event(1001);
        for (int i = 0; i < HIS_MAX; ++i) assert(eData.sig_count[i] == 1001u - i);
        assert(eData.sig_index <= HIS_MAX - 1);
        unchanged_settings();
    }
    finish_event(0); // empty intervals never displace stored entries
    assert(eData.sig_count[0] == 1001 && eData.sig_count[29] == 972);
    finish_event(UINT32_MAX);
    finish_event(1);
    assert(eData.sig_count[0] == 1 && eData.sig_count[1] == UINT32_MAX);
    assert(eData.sig_count[2] == 1001 && eData.sig_count[29] == 974);
    unchanged_settings();
    return 0;
}
'''
with tempfile.TemporaryDirectory(prefix='ms51-history-', dir=os.environ.get('MS51_TEST_WORK')) as directory:
    p = Path(directory)
    (p / 'test.c').write_text(prefix + source[start:end] + checks, encoding='utf-8')
    binary = p / ('test.exe' if os.name == 'nt' else 'test')
    subprocess.run([os.environ.get('CC', 'gcc'), '-std=c99', '-Wall', '-Wextra', '-Werror',
                    str(p / 'test.c'), '-o', str(binary)], check=True)
    subprocess.run([str(binary), str(p)], check=True)
    for n in (29, 30, 31):
        subprocess.run([str(binary), str(p / f'{n}.bin'), 'reboot'], check=True)
print('PASS: L00..L29 latest-first through 320 events; reboots at 29/30/31; all 256 stored indices; '
      'zero/uint32 durations; one commit per event; protected settings preserved')
