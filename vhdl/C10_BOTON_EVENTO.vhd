library IEEE;
use IEEE.STD_LOGIC_1164.ALL;

-- Boton activo en LOW y resistencia pull-up. Sin reloj derivado.
-- Sincronizador 2 FF + antirrebote. Emite 1 ciclo al pulsar, no al soltar.
entity C10_BOTON_EVENTO is
 generic (CLOCK_HZ : positive := 50000000; REBOTE_MS : positive := 25);
 port (reloj, reinicio_i, boton_n : in std_logic;
       pulsacion : out std_logic);
end C10_BOTON_EVENTO;
architecture RTL of C10_BOTON_EVENTO is
 constant CUENTA_LIMITE : positive := (CLOCK_HZ/1000)*REBOTE_MS;
 signal meta, sinc, estable : std_logic := '1';
 signal cuenta : integer range 0 to CUENTA_LIMITE := 0;
 signal pulso : std_logic := '0';
begin
 pulsacion <= pulso;
 process(reloj)
 begin
  if rising_edge(reloj) then
   meta <= boton_n;
   sinc <= meta;
   pulso <= '0';
   if reinicio_i='1' then
    meta<='1';sinc<='1';estable<='1';cuenta<=0;
   elsif sinc=estable then
    cuenta<=0;
   elsif cuenta=CUENTA_LIMITE then
    cuenta<=0;
    estable<=sinc;
    if sinc='0' then pulso<='1';end if;
   else
    cuenta<=cuenta+1;
   end if;
  end if;
 end process;
end RTL;
