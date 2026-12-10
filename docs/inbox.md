
## Day one - setting up 

the serial reader reads binary data from the USB port each *frame* and a USB read can end halfway through a frame so the decoder keeps incomplete bytes in a buffer for the next read. This disturbs the smoothness and we have to frame the incoming data

## serial_monitor.py
this reads from other modules and displays it in the terminal

## uwb_frame.py
this one turns the binary that the USB reads into numbers interprated as mil

## range_filter.py 

this one is supposed to smooth out the still moments the correct --bias-mm is 250 at the moment. 
