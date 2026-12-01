/* A deliberately unsafe example: the null branch reaches the load. */
int read_or_zero(const int *p) {
    if (p == 0) {
        return *p;
    }
    return *p;
}
