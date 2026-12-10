library IEEE;
use IEEE.STD_LOGIC_1164.ALL;

-- PWM original 50 Hz, 1 a 2 ms (0 a 180 nominales).
-- PWM apagado al reset hasta que controlador solicite activacion.
entity C7_CONTROL_SERVO is
 generic (CLOCK_HZ : positive := 50000000);
 port (reloj,reinicio_i,activo : in std_logic;
       angulo : in integer range 0 to 180;
       salida_pwm : out std_logic);
end C7_CONTROL_SERVO;
architecture RTL of C7_CONTROL_SERVO is
 constant CICLOS_TRAMA : positive := CLOCK_HZ/50;
 constant CICLOS_MIN : positive := CLOCK_HZ/1000;
 constant CICLOS_RANGO : positive := CLOCK_HZ/1000;
 signal contador_trama : integer range 0 to CICLOS_TRAMA-1 := 0;
begin
 salida_pwm <= '1' when activo='1' and
   contador_trama < CICLOS_MIN+(angulo*CICLOS_RANGO)/180 else '0';
 process(reloj) begin
  if rising_edge(reloj) then
   if reinicio_i='1' then contador_trama<=0;
   elsif contador_trama=CICLOS_TRAMA-1 then contador_trama<=0;
   else contador_trama<=contador_trama+1;end if;
  end if;
 end process;
end RTL;
