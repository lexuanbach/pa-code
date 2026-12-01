/* The null case returns before the load. Non-null callers must supply a
   pointer to a live, readable int; non-null alone does not establish that. */
int read_or_zero(const int *p) {
    if (p == 0) {
        return 0;
    }
    return *p;
}
