#include <stdint.h>
int64_t f(uint8_t *s, int64_t n) { int64_t t = 0; for (int64_t i = 0; i < n; i++) t += s + i; return t; }
