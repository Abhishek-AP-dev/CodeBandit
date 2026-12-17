// Deliberately insecure demo code for Code Bandit AI. Do not use this code.
#pragma once

#include <string>

// Copies a user name into a small fixed-size buffer and returns a greeting.
std::string greet(const char* name);

// Returns the value stored in a freshly allocated int, after deleting it.
int read_after_delete(int value);

// Adds a bonus to a score that may already be near the maximum int.
int add_bonus(int score, int bonus);

// Runs a ping command for a host name from the user.
int ping_host(const char* host);
