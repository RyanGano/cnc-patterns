"""
Regenerate_CardBox.pyw - double-click to rebuild every Card Box file.

Runs with pythonw, so no console window opens. It rebuilds:
  gcode/            full-name G-code (box sheets, lid pairs for both bits, coupon, re-cuts)
  svg/              Easel SVGs
  SD_CARD/          short-named copies -> copy these to the ROOT of the micro SD card
  SD_CARD_recuts/   short-named single-part re-cut files (only if you need one)
"""
import os, sys, threading, subprocess, traceback
import tkinter as tk
from tkinter import ttk, messagebox

HERE = os.path.dirname(os.path.abspath(__file__))
ART = os.path.join(HERE, 'art', 'BoxTopJointless.svg')
NEEDED = ['shapely', 'svgelements', 'matplotlib']
sys.path.insert(0, HERE)


def missing_packages():
    miss = []
    for m in NEEDED:
        try:
            __import__(m)
        except ImportError:
            miss.append(m)
    return miss


class App:
    def __init__(self, root):
        self.root = root
        root.title('Card Box - regenerate files')
        root.geometry('580x500')
        f = ttk.Frame(root, padding=14)
        f.pack(fill='both', expand=True)
        ttk.Label(f, text='Board thickness (mm) - measure with calipers').grid(row=0, column=0, sticky='w')
        self.thick = tk.StringVar(value='5.3')
        ttk.Entry(f, textvariable=self.thick, width=8).grid(row=0, column=1, sticky='w', padx=8)
        ttk.Label(f, text='Finger fit (mm per face) - from coupon 2, negative = tighter').grid(row=1, column=0, sticky='w', pady=(6, 0))
        self.fit = tk.StringVar(value='-0.25')
        ttk.Combobox(f, textvariable=self.fit, width=6,
                     values=['-0.05', '-0.10', '-0.15', '-0.20', '-0.25', '0.00', '0.05', '0.10']).grid(row=1, column=1, sticky='w', padx=8, pady=(6, 0))
        ttk.Label(f, text='Lid tongue gap (mm) - from coupon 2 strips').grid(row=2, column=0, sticky='w', pady=(6, 0))
        self.strip = tk.StringVar(value='0.05')
        ttk.Combobox(f, textvariable=self.strip, width=6, values=['0.10', '0.05', '0.00', '0.15', '0.30']).grid(row=2, column=1, sticky='w', padx=8, pady=(6, 0))
        btns = ttk.Frame(f)
        btns.grid(row=3, column=0, columnspan=2, sticky='w', pady=12)
        self.go = ttk.Button(btns, text='Regenerate all files', command=self.start)
        self.go.pack(side='left')
        self.inst = ttk.Button(btns, text='Install required Python parts', command=self.install)
        self.inst.pack(side='left', padx=8)
        self.log = tk.Text(f, height=16, wrap='word')
        self.log.grid(row=4, column=0, columnspan=2, sticky='nsew')
        f.rowconfigure(4, weight=1)
        f.columnconfigure(0, weight=1)
        miss = missing_packages()
        if miss:
            self.say('Missing Python parts: %s\nClick "Install required Python parts" once.\n' % ', '.join(miss))
        else:
            self.say('Ready. Output goes to:\n%s\n' % HERE)
        if not os.path.exists(ART):
            self.say('WARNING: lid art not found at\n%s\nLids will be cut without engraving.\n' % ART)

    def say(self, msg):
        self.root.after(0, lambda: (self.log.insert('end', msg + '\n'), self.log.see('end')))

    def install(self):
        def run():
            self.say('Installing %s ...' % ', '.join(NEEDED))
            flags = 0x08000000 if os.name == 'nt' else 0   # CREATE_NO_WINDOW
            py = sys.executable.replace('pythonw.exe', 'python.exe')
            r = subprocess.run([py, '-m', 'pip', 'install', '--user'] + NEEDED,
                               capture_output=True, text=True, creationflags=flags)
            self.say(r.stdout[-1500:] + r.stderr[-1500:])
            self.say('Done. Close and re-open this window.' if r.returncode == 0 else 'Install failed (see above).')
        threading.Thread(target=run, daemon=True).start()

    def start(self):
        try:
            t = float(self.thick.get()); fit = float(self.fit.get()); strip = float(self.strip.get())
            assert 3 < t < 12 and -0.5 < fit < 0.5 and -0.2 <= strip < 1
        except Exception:
            messagebox.showerror('Card Box', 'Thickness like 5.3, fit like -0.10, lid gap like 0.05')
            return
        if missing_packages():
            messagebox.showerror('Card Box', 'Click "Install required Python parts" first.')
            return
        self.go.state(['disabled'])
        threading.Thread(target=self.work, args=(t, fit, strip), daemon=True).start()

    def work(self, t, fit, strip=0.05):
        try:
            import cardbox
            common = ['--thickness', str(t), '--fit', str(fit), '--lid-fit', str(strip), '--out', HERE]
            self.say('Box sheets, fit coupon, re-cut files ...')
            cardbox.main(common)
            if os.path.exists(ART):
                for pair in ('2,3', '4,5', '6,7'):
                    for bit in ('vbit20', '1.2mm'):
                        self.say('Lids %s (%s) ...' % (pair.replace(',', '+'), bit))
                        cardbox.main(common + ['--art', ART, '--edition', pair,
                                               '--engrave-bit', bit, '--lids-only'])
            made = cardbox.make_sd_folders(HERE)
            self.say('\nDone. %d files in SD_CARD / SD_CARD_recuts.' % len(made))
            self.say('Copy everything inside SD_CARD to the ROOT of the micro SD card.')
        except SystemExit as e:
            self.say('Stopped: %s' % e)
        except Exception:
            self.say(traceback.format_exc())
        finally:
            self.root.after(0, lambda: self.go.state(['!disabled']))


if __name__ == '__main__':
    root = tk.Tk()
    App(root)
    root.mainloop()
