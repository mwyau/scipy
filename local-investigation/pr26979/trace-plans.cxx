#include <iostream>
#include <typeinfo>
#include "ducc0/fft/fft1d_impl.h"
int main()
{
    using ducc0::detail_fft::cfftpass;
    using ducc0::detail_fft::rfftpass;
    for (size_t length : {111, 146})
        std::cout << "real " << length << " "
                  << typeid(*rfftpass<double>::make_pass(length, true)).name() << '\n';
    for (size_t length : {73, 146, 224})
        std::cout << "complex " << length << " "
                  << typeid(*cfftpass<double>::make_pass(length, true)).name() << '\n';
}
