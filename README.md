# World Forge

Worldkeeper is a simple desktop app that helps fantasy writers keep track of the characters in their story world.

## Status
This is my CS361 course project. The main features are working.

## Features
* Add and view characters
* Save and load my world from a file
* Search characters
* Get name suggestions
* Set reminders about a character
* Export characters to a CSV or text file

## Microservices
Worldkeeper talks to four microservices using ZeroMQ. Each one runs in its own window.

1. Search and Filter (port 5561)
2. Random Name Generator (port 5575)
3. Reminder (port 5576)
4. Data Export (port 5577)

## How to run
1. Run `pip install pyzmq`
2. Start the four microservices
3. Run `python worldkeeper.py`
4. 
