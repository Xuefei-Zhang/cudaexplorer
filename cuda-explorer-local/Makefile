CUDA ?= /usr/local/cuda-13.2
CUPTI = $(CUDA)/extras/CUPTI

trace.so: trace.cpp
	$(CXX) -O2 -Wall -fPIC -shared -I$(CUDA)/include -I$(CUPTI)/include $< -L$(CUPTI)/lib64 -lcupti -o $@
