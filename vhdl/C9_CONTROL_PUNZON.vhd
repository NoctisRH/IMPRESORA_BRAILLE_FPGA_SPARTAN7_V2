library IEEE;
use IEEE.STD_LOGIC_1164.ALL;

-- Salida logica gate al MOSFET, NUNCA conectarla a bobina.
-- Pulso 1..1500ms, enfriamiento 100ms como V1.
entity C9_CONTROL_PUNZON is
 generic (CLOCK_HZ : positive := 50000000;
          MAX_PUNZON_MS : positive := 1500);
 port (reloj,reinicio_i,INICIO_TX,cancelar : in std_logic;
       duration_ms : in integer range 0 to MAX_PUNZON_MS;
       salida_punzon,ocupado,LISTO,terminado : out std_logic);
end C9_CONTROL_PUNZON;
architecture RTL of C9_CONTROL_PUNZON is
 constant CICLOS_ENFRIAMIENTO : positive := CLOCK_HZ/10;
 signal restantes : integer range 0 to (CLOCK_HZ/1000)*MAX_PUNZON_MS := 0;
 signal enfriamiento : integer range 0 to CICLOS_ENFRIAMIENTO := 0;
 signal finalizado : std_logic := '0';
begin
 salida_punzon <= '1' when restantes>0 and reinicio_i='0' and cancelar='0' else '0';
 ocupado <= '1' when restantes>0 else '0';
 LISTO <= '1' when restantes=0 and enfriamiento=0 else '0';
 terminado <= finalizado;
 process(reloj) begin
  if rising_edge(reloj) then
   finalizado<='0';
   if reinicio_i='1' or cancelar='1' then
     restantes<=0;
     if reinicio_i='1' then enfriamiento<=0;end if;
   else
     if enfriamiento>0 then enfriamiento<=enfriamiento-1;end if;
     if restantes>0 then
       if restantes=1 then
         restantes<=0;enfriamiento<=CICLOS_ENFRIAMIENTO;finalizado<='1';
       else restantes<=restantes-1;end if;
     elsif INICIO_TX='1' and enfriamiento=0 and duration_ms>0 then
       restantes<=(CLOCK_HZ/1000)*duration_ms;
     end if;
   end if;
  end if;
 end process;
end RTL;
