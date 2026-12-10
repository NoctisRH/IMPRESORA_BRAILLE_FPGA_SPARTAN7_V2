library IEEE;
use IEEE.STD_LOGIC_1164.ALL;
use IEEE.NUMERIC_STD.ALL;

-- C2_INTERPRETE_COMANDOS: recibe y verifica paquetes binarios completos desde C1_RECEPCION_UART.
-- Paquete fijo: A5 CMD XH XL YH YL ZH ZL RATE CHECK
-- CHECK = XOR de los nueve primeros bytes (incluyendo A5).
-- Las distancias son desplazamientos relativos SIGNED de 16 bits en medios pasos.
entity C2_INTERPRETE_COMANDOS is
  port(reloj : in std_logic; reinicio_i : in std_logic;
       dato_rx : in std_logic_vector(7 downto 0); dato_rx_valido : in std_logic;
       orden_valida : out std_logic; error_verificacion : out std_logic;
       orden : out std_logic_vector(7 downto 0);
       dx : out signed(15 downto 0); dy : out signed(15 downto 0);
       dz : out signed(15 downto 0); velocidad : out std_logic_vector(7 downto 0));
end C2_INTERPRETE_COMANDOS;
architecture RTL of C2_INTERPRETE_COMANDOS is
  signal indice : integer range 0 to 9 := 0;
  signal reg_xor : std_logic_vector(7 downto 0) := (others => '0');
  signal reg_orden, reg_velocidad : std_logic_vector(7 downto 0) := (others => '0');
  signal xh,xl,yh,yl,zh,zl : std_logic_vector(7 downto 0) := (others => '0');
  signal reg_valido_cmd, reg_error : std_logic := '0';
begin
  orden_valida <= reg_valido_cmd;
  error_verificacion <= reg_error;
  orden <= reg_orden;
  velocidad <= reg_velocidad;
  dx <= signed(xh & xl);
  dy <= signed(yh & yl);
  dz <= signed(zh & zl);
  process(reloj)
  begin
    if rising_edge(reloj) then
      reg_valido_cmd <= '0'; reg_error <= '0';
      if reinicio_i = '1' then
        indice <= 0; reg_xor <= (others => '0');
      elsif dato_rx_valido = '1' then
        if indice = 0 then
          if dato_rx = x"A5" then
            reg_xor <= dato_rx; indice <= 1;
          end if;
        elsif indice = 9 then
          if dato_rx = reg_xor then reg_valido_cmd <= '1';
          else reg_error <= '1'; end if;
          indice <= 0;
        else
          reg_xor <= reg_xor xor dato_rx;
          case indice is
            when 1 => reg_orden <= dato_rx;
            when 2 => xh <= dato_rx;
            when 3 => xl <= dato_rx;
            when 4 => yh <= dato_rx;
            when 5 => yl <= dato_rx;
            when 6 => zh <= dato_rx;
            when 7 => zl <= dato_rx;
            when 8 => reg_velocidad <= dato_rx;
            when others => null;
          end case;
          indice <= indice + 1;
        end if;
      end if;
    end if;
  end process;
end RTL;
