#include <stdint.h>
int64_t g(int64_t a, int64_t b) { return a * b; }
int64_t f(int64_t a) { return g(a); }
