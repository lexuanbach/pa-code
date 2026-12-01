#include <stdlib.h>
int main(int argc, char **argv) {
    int *a = malloc(4 * sizeof *a);
    if (a == NULL) return 2;
    for (int i = 0; i < 4; ++i) a[i] = 10 + i;
    /* Use a runtime index so the access is observable in this tutorial. */
    int index = argc > 1 ? atoi(argv[1]) : 0;
    volatile int value = a[index];
    (void)value;
    free(a);
    return 0;
}
