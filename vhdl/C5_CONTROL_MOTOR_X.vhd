library IEEE;
use IEEE.STD_LOGIC_1164.ALL;

-- Eje X: pulso STEP de ancho fijo y DIR/EN para TMC2208.
-- Un pulso tick = un micropaso. MS1/MS2 del driver van a GND en hardware.
entity C5_CONTROL_MOTOR_X is
 generic (CLOCK_HZ : positive := 50000000; ANCHO_PASO_US : positive := 5);
 port (reloj,reinicio_i,enable,pulso_paso,sentido : in std_logic;
       salida_paso,salida_sentido,salida_enable_n : out std_logic);
end C5_CONTROL_MOTOR_X;
architecture RTL of C5_CONTROL_MOTOR_X is
 constant CICLOS_PASO_ALTO : positive := (CLOCK_HZ/1000000)*ANCHO_PASO_US;
 signal restantes : integer range 0 to CICLOS_PASO_ALTO := 0;
begin
 assert CICLOS_PASO_ALTO>0 report "ANCHO_PASO_US debe producir al menos un ciclo" severity failure;
 salida_paso <= '1' when restantes>0 and enable='1' and reinicio_i='0' else '0';
 salida_sentido <= not sentido;
 salida_enable_n <= not enable;
 process(reloj) begin
  if rising_edge(reloj) then
   if reinicio_i='1' or enable='0' then restantes<=0;
   elsif pulso_paso='1' then restantes<=CICLOS_PASO_ALTO;
   elsif restantes>0 then restantes<=restantes-1;
   end if;
  end if;
 end process;
end RTL;
