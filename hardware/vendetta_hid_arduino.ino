/*
 * VenDetta v35.0 — Hardware USB HID Bridge for Arduino Leonardo / Pro Micro (ATmega32U4)
 * Flash once using Arduino IDE -> Select your COM Port inside VenDetta "الأوتو فارم الذكي" tab!
 * Windows & BattlEye see 100% genuine USB Hardware Mouse + Keyboard inputs (ZERO LLMHF_INJECTED!).
 *
 * Serial Protocol (115200 baud, newline terminated):
 *   M <dx> <dy>     -> Relative Mouse Move
 *   C <L|R> <ms>    -> Mouse Click (Left/Right)
 *   D <L|R>         -> Mouse Button Down
 *   U <L|R>         -> Mouse Button Up
 *   K <key> <ms>    -> Keyboard Press & Release (q,w,e,r,d,f,a,s,1,2,3,space)
 */
#include <Mouse.h>
#include <Keyboard.h>

String buf = "";

void setup() {
  Serial.begin(115200);
  Mouse.begin();
  Keyboard.begin();
}

void execCmd(String line) {
  line.trim();
  if (line.length() == 0) return;
  char cmd = line.charAt(0);
  if (cmd == 'M') {
    int sp1 = line.indexOf(' ');
    int sp2 = line.indexOf(' ', sp1 + 1);
    if (sp1 > 0 && sp2 > sp1) {
      int dx = line.substring(sp1 + 1, sp2).toInt();
      int dy = line.substring(sp2 + 1).toInt();
      while (dx != 0 || dy != 0) {
        int sx = constrain(dx, -120, 120);
        int sy = constrain(dy, -120, 120);
        Mouse.move(sx, sy, 0);
        dx -= sx; dy -= sy;
      }
    }
  } else if (cmd == 'C' || cmd == 'D' || cmd == 'U') {
    int sp1 = line.indexOf(' ');
    if (sp1 > 0) {
      char bch = line.charAt(sp1 + 1);
      uint8_t btn = (bch == 'R') ? MOUSE_RIGHT : MOUSE_LEFT;
      if (cmd == 'D') {
        Mouse.press(btn);
      } else if (cmd == 'U') {
        Mouse.release(btn);
      } else {
        int sp2 = line.indexOf(' ', sp1 + 1);
        int ms = (sp2 > 0) ? constrain(line.substring(sp2 + 1).toInt(), 20, 180) : 55;
        Mouse.press(btn);
        delay(ms);
        Mouse.release(btn);
      }
    }
  } else if (cmd == 'K') {
    int sp1 = line.indexOf(' ');
    int sp2 = line.indexOf(' ', sp1 + 1);
    if (sp1 > 0) {
      String k = (sp2 > 0) ? line.substring(sp1 + 1, sp2) : line.substring(sp1 + 1);
      int ms = (sp2 > 0) ? constrain(line.substring(sp2 + 1).toInt(), 25, 180) : 60;
      uint8_t kc = (k == "space") ? ' ' : (uint8_t)k.charAt(0);
      Keyboard.press(kc);
      delay(ms);
      Keyboard.release(kc);
    }
  }
}

void loop() {
  while (Serial.available()) {
    char c = Serial.read();
    if (c == '\n') {
      execCmd(buf);
      buf = "";
    } else if (c != '\r') {
      buf += c;
    }
  }
}
