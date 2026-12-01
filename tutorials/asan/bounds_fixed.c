#include <stdlib.h>
int main(int argc, char **argv) {
    int *a = malloc(4 * sizeof *a);
    if (a == NULL) return 2;
    for (int i = 0; i < 4; ++i) a[i] = 10 + i;
    int index = argc > 1 ? atoi(argv[1]) : 0;
    /* The exercise uses small decimal arguments; robust text parsing is
       a separate interface obligation, not established by atoi. */
    if (index < 0 || index >= 4) {
        free(a);
        return 1;
    }
    volatile int value = a[index];
    (void)value;
    free(a);
    return 0;
}
