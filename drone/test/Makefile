# Testes de logica rodando no PC, sem placa e sem PlatformIO.
#
#   cd drone/test && make          # roda os testes
#   cd drone/test && make syntax   # checa o firmware inteiro das duas placas
#
# Verificam o que nao da para conferir olhando: convencoes de sinal do AHRS, do
# mixer e do desvio, fiacao do driver de motor, anti-windup do PID, fusao de
# altitude, fluxo optico, SHA-1 e o enquadramento do WebSocket.
# Rode sempre que mexer em ganhos, em pinos ou em qualquer sinal.

CXX      ?= g++
CXXFLAGS := -std=gnu++17 -O1 -Wall -Wextra -Wno-unused-parameter \
            -I../include -Istubs

SRC := tests.cpp stubs/stubs.cpp \
       ../src/ahrs.cpp ../src/pid.cpp ../src/motors.cpp \
       ../src/altitude.cpp ../src/avoidance.cpp ../src/rangefinder.cpp \
       ../src/sha1.cpp ../src/websocket.cpp ../src/platform.cpp \
       ../src/opticalflow.cpp

# Arquivos que dependem do WiFi da placa nao entram na compilacao do host;
# para eles vale a checagem cruzada de sintaxe abaixo.
SYNTAX_SRC := ../src/bmi160.cpp ../src/bmp280.cpp ../src/ahrs.cpp ../src/pid.cpp \
              ../src/motors.cpp ../src/rangefinder.cpp ../src/altitude.cpp \
              ../src/avoidance.cpp ../src/battery.cpp ../src/sha1.cpp \
              ../src/websocket.cpp ../src/platform.cpp ../src/opticalflow.cpp ../src/main.cpp

.PHONY: all check syntax flowhw rotas fonte clean sim sim_asan
all: check

check: tests flowhw rotas fonte
	./tests

# MODO_FONTE (motores limitados para fonte fraca): teto por motor, teto da soma e rampa
fonte: fonte/teste_fonte.cpp ../src/motors.cpp ../include/config.h ../include/motors.h stubs/stubs.cpp
	$(CXX) $(CXXFLAGS) -DMODO_FONTE=1 -o fonte/teste_fonte_bin fonte/teste_fonte.cpp ../src/motors.cpp ../src/platform.cpp stubs/stubs.cpp
	./fonte/teste_fonte_bin

# as duas rotas de radio terra <-> drone (include/rotas.h) contra um radio simulado com perda
rotas: rotas/teste_rotas.cpp ../include/rotas.h
	$(CXX) $(CXXFLAGS) -O2 -o rotas/teste_rotas_bin rotas/teste_rotas.cpp
	./rotas/teste_rotas_bin

# driver do PMW3901 (fluxo optico) contra um sensor simulado em stubs/SPI.h
flowhw: flowhw.cpp ../src/opticalflow.cpp stubs/stubs.cpp stubs/SPI.h
	$(CXX) $(CXXFLAGS) -DFLOW_HW_TEST -DPIN_FLOW_CS=26 -DPIN_FLOW_SCK=33 \
	  -DPIN_FLOW_MOSI=25 -DPIN_FLOW_MISO=32 -o flowhw_bin flowhw.cpp ../src/opticalflow.cpp stubs/stubs.cpp
	./flowhw_bin

tests: $(SRC) ../include/config.h
	$(CXX) $(CXXFLAGS) -o $@ $(SRC)

syntax:
	$(CXX) $(CXXFLAGS) -fsyntax-only $(SYNTAX_SRC)
	@echo "sintaxe ok"

# Simulador SIL: o firmware inteiro (main.cpp + drivers) contra um drone simulado.
#   make sim            -> todos os cenarios, 12 sementes cada (Monte Carlo)
#   ./sim_bin althold 3 -v   -> um cenario, com o Serial do firmware na tela
SIM_SRC := sim/sim.cpp ../src/main.cpp ../src/bmi160.cpp ../src/bmp280.cpp ../src/ahrs.cpp \
           ../src/pid.cpp ../src/motors.cpp ../src/rangefinder.cpp ../src/altitude.cpp \
           ../src/avoidance.cpp ../src/battery.cpp ../src/platform.cpp ../src/opticalflow.cpp \
           ../src/protocol.cpp
SIM_FLAGS := -std=gnu++17 -g -Wall -Wextra -Wno-unused-parameter -DSIM_PINOS_ESP32 -DFLOW_HW_TEST \
             -Isim -I../include

sim_bin: $(SIM_SRC) sim/Arduino.h sim/Wire.h sim/SPI.h ../include/config.h
	$(CXX) $(SIM_FLAGS) -O2 -o $@ $(SIM_SRC)

# Mesmo simulador com o IR ligado (TEM_IR 1, para quando chegarem os FC-51)
sim_ir_bin: $(SIM_SRC) sim/Arduino.h sim/Wire.h sim/SPI.h
	$(CXX) $(SIM_FLAGS) -DTEM_IR=1 -O2 -o $@ $(SIM_SRC)

sim_ir: sim_ir_bin
	./sim_ir_bin desvio_ir 1 && ./sim_ir_bin desvio_ir 2 && ./sim_ir_bin desvio_ir 3

sim: sim_bin
	./sim_bin 12

# o mesmo, com AddressSanitizer + UndefinedBehaviorSanitizer (estouro de memoria, NaN em int...)
sim_asan: $(SIM_SRC)
	$(CXX) $(SIM_FLAGS) -O1 -fsanitize=address,undefined -fno-omit-frame-pointer -o sim_asan_bin $(SIM_SRC)
	./sim_asan_bin 2

clean:
	rm -f tests flowhw_bin sim_bin sim_asan_bin
