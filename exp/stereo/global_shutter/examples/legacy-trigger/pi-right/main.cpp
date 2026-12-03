
#include <iostream>
#include <fstream>
#include <string>
#include <thread>
#include <chrono>

using namespace std;

const string CHIP = "/sys/class/pwm/pwmchip0/";
const string PWM = CHIP + "pwm0/";

void writeFile(const string& path, const string& value) {
    ofstream file(path);
    if (!file) {
        cerr << "Cannot open: " << path << endl;
        exit(1);
    }
    file << value;
    if (!file) {
        cerr << "Cannot write: " << path << endl;
        exit(1);
    }
}

int main() {
    constexpr int FPS = 30;
    constexpr int EXPOSURE_US = 6000;

    // IMX296 exposure = low pulse width + 14.26 us
    const int period_ns = 1000000000 / FPS;
    const int low_ns = EXPOSURE_US * 1000 - 14260;

    // Export PWM channel if not already exported
    ifstream existing(PWM + "enable");
    if (!existing.good()) {
        writeFile(CHIP + "export", "0");
        this_thread::sleep_for(chrono::milliseconds(200));
    }

    // Configure hardware PWM
    writeFile(PWM + "enable", "0");
    writeFile(PWM + "period", to_string(period_ns));
    writeFile(PWM + "duty_cycle", to_string(low_ns));
    writeFile(PWM + "polarity", "inversed");

    // Start continuous trigger
    writeFile(PWM + "enable", "1");

    cout << "Trigger running at " << FPS << " FPS\n";
    cout << "Exposure: " << EXPOSURE_US << " us\n";

    return 0;
}
 
