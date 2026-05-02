import os
import sys
import time
import logging
import spidev
import lgpio

logger = logging.getLogger(__name__)

class RaspberryPi:
    RST_PIN  = 17
    DC_PIN   = 25
    CS_PIN   = 8
    BUSY_PIN = 24
    PWR_PIN  = 18
    MOSI_PIN = 10
    SCLK_PIN = 11

    def __init__(self):
        self._chip = lgpio.gpiochip_open(0)
        lgpio.gpio_claim_output(self._chip, self.RST_PIN)
        lgpio.gpio_claim_output(self._chip, self.DC_PIN)
        lgpio.gpio_claim_output(self._chip, self.PWR_PIN)
        lgpio.gpio_claim_input(self._chip, self.BUSY_PIN)
        self.SPI = spidev.SpiDev()

    def digital_write(self, pin, value):
        if pin == self.CS_PIN:
            return  # spidev owns CS, ignore manual toggling
        lgpio.gpio_write(self._chip, pin, value)

    def digital_read(self, pin):
        return lgpio.gpio_read(self._chip, pin)

    def delay_ms(self, delaytime):
        time.sleep(delaytime / 1000.0)

    def spi_writebyte(self, data):
        self.SPI.writebytes(data)

    def spi_writebyte2(self, data):
        self.SPI.writebytes2(data)

    def module_init(self, cleanup=False):
        lgpio.gpio_write(self._chip, self.PWR_PIN, 1)
        self.SPI.open(0, 0)
        self.SPI.max_speed_hz = 4000000
        self.SPI.mode = 0b00
        return 0

    def module_exit(self, cleanup=False):
        self.SPI.close()
        lgpio.gpio_write(self._chip, self.RST_PIN, 0)
        lgpio.gpio_write(self._chip, self.DC_PIN,  0)
        lgpio.gpio_write(self._chip, self.PWR_PIN, 0)
        if cleanup:
            lgpio.gpiochip_close(self._chip)

implementation = RaspberryPi()

for func in [x for x in dir(implementation) if not x.startswith('_')]:
    setattr(sys.modules[__name__], func, getattr(implementation, func))
