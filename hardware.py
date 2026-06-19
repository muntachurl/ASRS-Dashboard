import serial
import time
import threading

class ASRSHardware:
    def __init__(self, port='COM3', baudrate=9600, socketio=None):
        self.port = port
        self.baudrate = baudrate
        self.serial_conn = None
        self.simulation_mode = False
        self.socketio = socketio
        self.connect()

    def connect(self):
        try:
            self.serial_conn = serial.Serial(self.port, self.baudrate, timeout=1)
            print(f"Connected to hardware on {self.port}")
            self.simulation_mode = False
        except serial.SerialException:
            print(f"WARNING: Could not connect to {self.port}. Running in SIMULATION MODE.")
            self.simulation_mode = True

    def emit_log(self, message):
        print(f"[Hardware] {message}")
        if self.socketio:
            self.socketio.emit('hardware_update', {'log': message})

    def move_to(self, x, y):
        cmd = f"G0 X{x} Y{y}\n"
        self._send_command(cmd, f"Moving Gantry to Slot X:{x} Y:{y}...")
        
        # Simulate movement time
        time.sleep(1.5)
        self.emit_log(f"Arrived at Slot X:{x} Y:{y}.")

    def grip(self):
        self._send_command("M1 (Grip)\n", "Activating Soft Gripper...")
        time.sleep(1)
        self.emit_log("Item gripped successfully.")

    def release(self):
        self._send_command("M0 (Release)\n", "Releasing Soft Gripper...")
        time.sleep(1)
        self.emit_log("Item released.")

    def _send_command(self, cmd, log_msg):
        self.emit_log(log_msg)
        if not self.simulation_mode and self.serial_conn:
            self.serial_conn.write(cmd.encode())
            # In a real system, we'd wait for an "OK" response here
        
    def execute_job(self, job_type, x, y):
        def job_thread():
            self.emit_log(f"--- Starting Job: {job_type} ---")
            self.move_to(x, y)
            if job_type == 'Retrieve':
                self.grip()
                self.move_to(0, 0) # Output tray
                self.release()
            elif job_type == 'Store':
                self.move_to(0, 0) # Input tray
                self.grip()
                self.move_to(x, y)
                self.release()
            elif job_type == 'Eject_Expired':
                self.grip()
                self.move_to(-1, -1) # Trash/Disposal tray
                self.release()
            self.emit_log(f"--- Job '{job_type}' Completed ---")
            
        # Run hardware blocking tasks in a background thread
        thread = threading.Thread(target=job_thread)
        thread.daemon = True
        thread.start()

# Global instance will be created in app.py
