library IEEE;
use IEEE.STD_LOGIC_1164.ALL;
use IEEE.NUMERIC_STD.ALL;

-- C1_RECEPCION_UART: receptor UART, 8 bits, sin paridad, un bit de parada (8N1).
-- Todas las transiciones usan clk; no se generan relojes secundarios.
entity C1_RECEPCION_UART is
  generic (CLOCK_HZ : positive := 50000000; BAUD : positive := 115200);
  port (reloj : in std_logic; reinicio_i : in std_logic; rx : in std_logic;
        dato_salida : out std_logic_vector(7 downto 0); dato_valido : out std_logic);
end C1_RECEPCION_UART;

architecture RTL of C1_RECEPCION_UART is
  constant CICLOS : positive := (CLOCK_HZ + BAUD/2) / BAUD;
  type tipo_estado is (ESPERA, INICIO, DATOS, PARADA);
  signal estado : tipo_estado := ESPERA;
  signal rx_meta, rx_sinc : std_logic := '1';
  signal temporizador : integer range 0 to CICLOS-1 := 0;
  signal indice_bit : integer range 0 to 7 := 0;
  signal reg_desplazamiento : std_logic_vector(7 downto 0) := (others => '0');
  signal reg_dato : std_logic_vector(7 downto 0) := (others => '0');
  signal reg_valido : std_logic := '0';
begin
  dato_salida <= reg_dato;
  dato_valido <= reg_valido;
  process(reloj)
  begin
    if rising_edge(reloj) then
      rx_meta <= rx;
      rx_sinc <= rx_meta;
      reg_valido <= '0';
      if reinicio_i = '1' then
        estado <= ESPERA;
        temporizador <= 0;
        indice_bit <= 0;
        rx_meta <= '1';
        rx_sinc <= '1';
      else
        case estado is
          when ESPERA =>
            temporizador <= 0;
            if rx_sinc = '0' then estado <= INICIO; end if;
          when INICIO =>
            if temporizador = (CICLOS/2)-1 then
              temporizador <= 0;
              if rx_sinc = '0' then estado <= DATOS;
              else estado <= ESPERA; end if;
            else temporizador <= temporizador + 1; end if;
          when DATOS =>
            if temporizador = CICLOS-1 then
              temporizador <= 0;
              reg_desplazamiento(indice_bit) <= rx_sinc;
              if indice_bit = 7 then indice_bit <= 0; estado <= PARADA;
              else indice_bit <= indice_bit + 1; end if;
            else temporizador <= temporizador + 1; end if;
          when PARADA =>
            if temporizador = CICLOS-1 then
              temporizador <= 0;
              estado <= ESPERA;
              if rx_sinc = '1' then
                reg_dato <= reg_desplazamiento;
                reg_valido <= '1';
              end if;
            else temporizador <= temporizador + 1; end if;
        end case;
      end if;
    end if;
  end process;
end RTL;
