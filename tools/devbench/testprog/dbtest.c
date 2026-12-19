/* dbtest: the debug-test program of the DevBench debugger tests.
 *
 * Nested and recursive calls, a global counter, a hardware poke and a loop.
 * testprog/dbtest.s is its hand-assembled counterpart (markers `;@ N` tie
 * instructions to the lines below); the tests use that, so they need no
 * cross compiler.  To build the real thing:  see testprog/Makefile. */
#include <stdint.h>

volatile uint16_t counter;

static int32_t sum(int32_t n)
{
    if (n <= 1)
        return n;
    return n + sum(n - 1);
}

int main(void)
{
    int32_t total;
    counter = 0;
    total = sum(3);
    *(volatile uint16_t *)0xffff8240 = 0x0777;   /* palette 0 */
    for (int i = 0; i < 4; i++)
        counter++;
    return (int)total;
}
