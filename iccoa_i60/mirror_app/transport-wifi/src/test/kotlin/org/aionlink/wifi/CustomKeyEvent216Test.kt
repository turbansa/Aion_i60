package org.aionlink.wifi
import org.aionlink.iccoa.UCarFrameWriter
import org.junit.Assert.*
import org.junit.Test
class CustomKeyEvent216Test {
  @Test fun decodeNextDown() {
    val body = UCarFrameWriter.varintField(1, 0) + UCarFrameWriter.varintField(2, 87) +
      UCarFrameWriter.varintField(4, 123456789L)
    val k = CustomKeyEvent.decode(body)
    assertEquals(0, k.action); assertEquals(87, k.keyCode)
    assertEquals(0, k.metaState); assertEquals(123456789L, k.timestampMs)
    assertEquals("NEXT", CustomKeyEvent.keyName(87))
    assertEquals("PREVIOUS", CustomKeyEvent.keyName(88))
    assertEquals("PLAY", CustomKeyEvent.keyName(126))
    assertEquals("PAUSE", CustomKeyEvent.keyName(127))
    assertEquals("PLAY_PAUSE", CustomKeyEvent.keyName(85))
  }
  @Test fun decodeEmptyDefaults() {
    val k = CustomKeyEvent.decode(ByteArray(0))
    assertEquals(0, k.keyCode)
  }
}
