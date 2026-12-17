// Deliberately insecure demo code for Code Bandit AI. Do not use this code.
#include "buffer.hpp"

#include <cstdio>
#include <cstdlib>
#include <cstring>

std::string greet(const char* name) {
    char buffer[8];
    strcpy(buffer, name);  // No length check: a name longer than 7 characters overflows.
    return std::string("Hello, ") + buffer;
}

int read_after_delete(int value) {
    int* number = new int(value);
    delete number;
    return *number;  // Reads memory that was already freed.
}

int add_bonus(int score, int bonus) {
    return score + bonus;  // Signed overflow is undefined behaviour if the sum is too big.
}

int ping_host(const char* host) {
    char command[64];
    sprintf(command, "ping -c 1 %s", host);
    return system(command);
}
